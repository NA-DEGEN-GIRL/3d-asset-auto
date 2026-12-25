"""Blender side of hair.py wind: `prepare` the body for collision, then `render` the simulated strands.

blender -b -P scene.py -- prepare|render CACHE BODY FRAMES
"""

import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

GRID_CELLS_PER_SKULL = 21


def body_meshes(scene):
    return [item for item in scene.objects if item.type == "MESH"]


def lower_arms(rig, names, degrees=58):
    for name in names:
        bone = rig.pose.bones[name]
        reach = rig.matrix_world.to_3x3() @ (bone.tail - bone.head)
        pivot = Matrix.Translation(bone.matrix.to_translation())
        turn = Matrix.Rotation(math.radians(degrees) * (1 if reach.x > 0 else -1), 4, "Y")
        bone.matrix = pivot @ turn @ pivot.inverted() @ bone.matrix
        bpy.context.view_layer.update()


def prepare(cache, body, shot):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(body))
    scene = bpy.context.scene
    for item in body_meshes(scene):
        if item.name.startswith(("Icosphere", *shot["hide"])):  # Icosphere: the importer's bone display shape.
            bpy.data.objects.remove(item)
    rig = next((item for item in scene.objects if item.type == "ARMATURE"), None)
    if rig is None and (shot["at_bone"] or shot["lower_arms"]):
        raise SystemExit("--at-bone and --lower-arms need a body with an armature")
    offset = Vector(shot["offset"])
    if shot["at_bone"]:
        offset += rig.matrix_world @ rig.data.bones[shot["at_bone"]].head_local
    if shot["lower_arms"]:
        lower_arms(rig, shot["lower_arms"])

    data = np.load(cache / "strands.npz")
    placed, scale = data["points"] + np.array(offset, np.float32), float(data["scale"])
    vertices, faces, graph = [], [], bpy.context.evaluated_depsgraph_get()
    for item in body_meshes(scene):
        shown = item.evaluated_get(graph)
        mesh, first = shown.to_mesh(), len(vertices)
        vertices += [shown.matrix_world @ vertex.co for vertex in mesh.vertices]
        faces += [[first + index for index in face.vertices] for face in mesh.polygons]
    tree = BVHTree.FromPolygons(vertices, faces)
    step = 0.2667 * scale / GRID_CELLS_PER_SKULL
    low, high = placed.min(0) - 0.25 * scale, placed.max(0) + 0.25 * scale
    shape = np.ceil((high - low) / step).astype(int) + 1
    distance = np.empty(shape, np.float32)
    for index in np.ndindex(*shape):
        point = Vector(low + step * np.array(index))
        near, normal, _, gap = tree.find_nearest(point)
        distance[index] = gap if (point - near).dot(normal) >= 0 else -gap
    np.savez(cache / "body.npz", distance=distance, low=low, step=step, placed=placed, offset=np.array(offset))
    bpy.ops.wm.save_as_mainfile(filepath=str(cache / "body.blend"))
    print("PREPARED", len(faces), "faces, grid", tuple(shape), flush=True)


def tint_scalp(scene, scalp, faces, color, scale):
    """Colour the skin under the hair, so lifting strands do not flash a bald crown."""
    tree = BVHTree.FromPolygons([Vector(v) for v in scalp.tolist()], faces.tolist())
    for item in body_meshes(scene):
        near = [tree.find_nearest(item.matrix_world @ vertex.co)[3] for vertex in item.data.vertices]
        # AnyHair's scalp sits inside a large stylised skull: the crown and nape stay within this gap of it,
        # the forehead and cheeks do not.
        cover = 1 - np.clip((np.array(near) / scale - 0.12) / 0.03, 0, 1)
        if not cover.any():
            continue
        item.data.attributes.new("scalp", "FLOAT", "POINT").data.foreach_set("value", cover.astype(np.float32))
        for slot in item.material_slots:
            slot.material = slot.material.copy()
            tree_nodes = slot.material.node_tree
            shader = next((n for n in tree_nodes.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if shader is None:
                continue
            base, mix = shader.inputs["Base Color"], tree_nodes.nodes.new("ShaderNodeMix")
            mask = tree_nodes.nodes.new("ShaderNodeAttribute")
            mix.data_type, mask.attribute_name = "RGBA", "scalp"
            if base.links:
                tree_nodes.links.new(base.links[0].from_socket, mix.inputs[6])
            else:
                mix.inputs[6].default_value = base.default_value
            mix.inputs[7].default_value = (*color, 1)
            tree_nodes.links.new(mask.outputs["Fac"], mix.inputs[0])
            tree_nodes.links.new(mix.outputs[2], base)


def strand_object(scene, data, scale):
    lengths = data["lengths"]
    curves = bpy.data.hair_curves.new("hair")
    curves.add_curves(lengths.tolist())
    scene.collection.objects.link(bpy.data.objects.new("hair", curves))

    def attribute(name, kind, domain):
        return curves.attributes.get(name) or curves.attributes.new(name, kind, domain)

    attribute("curve_type", "INT8", "CURVE").data.foreach_set("value", np.ones(len(lengths), np.int32))
    # A stylised head is larger than life but has no more strands, so thicken them to keep it covered.
    attribute("radius", "FLOAT", "POINT").data.foreach_set("value", data["radius"] * max(1.0, 2 * scale))
    # The source mesh paints its own shading; soften it, then vary strands so they read as separate hairs.
    color = data["color"]
    even = np.median(color, 0)
    vary = np.random.default_rng(1).normal(1, 0.16, len(lengths)).clip(0.6, 1.4)
    color = (0.5 * color + 0.5 * even) * np.repeat(vary, lengths)[:, None]
    rgba = np.c_[color, np.ones(len(color))].astype(np.float32)
    attribute("tint", "FLOAT_COLOR", "POINT").data.foreach_set("color", rgba.ravel())
    material = bpy.data.materials.new("strand")
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader, tint = nodes["Principled BSDF"], nodes.new("ShaderNodeAttribute")
    tint.attribute_name = "tint"
    links.new(tint.outputs["Color"], shader.inputs["Base Color"])
    shader.inputs["Roughness"].default_value = 0.42
    curves.materials.append(material)
    return curves, even


def aim(item, target):
    item.rotation_euler = (target - item.location).to_track_quat("-Z", "Y").to_euler()


def render(cache, frames, shot):
    bpy.ops.wm.open_mainfile(filepath=str(cache / "body.blend"))
    scene, data, grid = bpy.context.scene, np.load(cache / "strands.npz"), np.load(cache / "body.npz")
    scale, placed = float(data["scale"]), grid["placed"]
    curves, color = strand_object(scene, data, scale)
    tint_scalp(scene, data["scalp"] + grid["offset"], data["scalp_faces"], color * 0.75, scale)

    if os.environ.get("ASSET_AUTO_BLENDER_CPU") == "1":  # Set when the host policy keeps Blender off its GPUs.
        scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
        scene.cycles.samples, scene.cycles.use_denoising = shot["samples"] or 16, True
        scene.cycles_curves.shape = "RIBBONS"
    else:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.eevee.taa_render_samples = shot["samples"] or 64
        scene.render.hair_type = "STRIP"
    scene.render.resolution_x = scene.render.resolution_y = shot["size"]
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("world")
    scene.world, world.use_nodes = world, True
    background = world.node_tree.nodes["Background"]
    background.inputs[0].default_value, background.inputs[1].default_value = (0.20, 0.25, 0.34, 1), 0.8

    turn = Matrix.Rotation(shot["facing"], 3, "Z")
    towards = Vector((*shot["blows_towards"], 0))
    side = 1 if (turn.inverted() @ towards).x >= 0 else -1
    low, high = placed.min(0), placed.max(0)
    head = Vector(data["scalp"].mean(0) + grid["offset"])
    framing = max(1.64 * float(high[2] - low[2]), 1.6 * scale)
    centre = Vector((head.x, head.y, float(high[2] + low[2]) / 2 - 0.045 * framing))
    for place, energy, size, light_color in (((-2.2, -3, 2.6), 300, 1.6, (1, 0.96, 0.9)),
                                             ((3, -2, 1), 70, 4, (0.75, 0.85, 1)),
                                             ((1.5, 3, 3), 330, 1.6, (0.85, 0.92, 1))):
        light = bpy.data.lights.new("light", "AREA")
        light.shape, light.energy, light.size, light.color = "DISK", energy * scale**2, size * scale, light_color
        lamp = bpy.data.objects.new("light", light)
        scene.collection.objects.link(lamp)
        lamp.location = head + turn @ Vector(place) * scale
        aim(lamp, head)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", framing
    scene.collection.objects.link(camera)
    scene.camera = camera

    count = len(list((cache / "positions").glob("*.npy")))
    for index, frame in enumerate(range(0, count, shot["step"])):
        curves.attributes["position"].data.foreach_set(
            "vector", np.load(cache / "positions" / f"{frame:04d}.npy").ravel())
        curves.update_tag()
        for view in shot["views"]:
            away = Vector((1.0 * side, -3.8, 0.35)) if view == "front" else Vector((-1.6 * side, 3.6, 0.55))
            away = turn @ away * scale * 2
            right = Vector((0, 0, 1)).cross(away).normalized()
            target = centre + right * right.dot(towards) * 0.17 * framing  # Leave room downwind.
            camera.location = target + away
            aim(camera, target)
            scene.render.filepath = str(frames / f"{view}_{index:04d}.png")
            bpy.ops.render.render(write_still=True)
        print("FRAME", frame, flush=True)


if __name__ == "__main__":
    stage, folder, source, output = sys.argv[sys.argv.index("--") + 1:]
    settings = json.loads((Path(folder) / "shot.json").read_text(encoding="utf-8"))
    if stage == "prepare":
        prepare(Path(folder), Path(source), settings)
    else:
        render(Path(folder), Path(output), settings)
