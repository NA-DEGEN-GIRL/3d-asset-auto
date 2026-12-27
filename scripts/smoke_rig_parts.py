"""Real Blender join/restore smoke for rigging a model of several objects; a synthetic rig stands in for the bridge."""

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def snapshot():
    import bpy

    return {obj.name: {"world": [[round(value, 5) for value in obj.matrix_world @ vertex.co] for vertex in obj.data.vertices],
                       # Without the winding: a mirrored object is delivered with its faces turned the right way round.
                       "faces": [sorted([obj.data.loops[loop].vertex_index, *(list(layer.data[loop].uv) for layer in obj.data.uv_layers)]
                                        for loop in polygon.loop_indices) for polygon in obj.data.polygons],
                       "materials": [material.name for material in obj.data.materials]}
            for obj in bpy.context.scene.objects if obj.type == "MESH"}


def fixture(sandbox):
    """Separate objects: moved, scaled and mirrored, two sharing one mesh, one with a live modifier, one sheared by its parent."""
    import bpy
    from mathutils import Matrix

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=.3, location=(0, 0, .3))
    body = bpy.context.object
    body.name = "body"
    bpy.ops.mesh.primitive_cube_add(size=.2, location=(.6, 0, .3))
    left = bpy.context.object
    left.name, left.scale = "left", (1, .5, 1.5)
    left.data.normals_split_custom_set([tuple(corner.vector) for corner in left.data.corner_normals])  # As after a GLB import.
    right = bpy.data.objects.new("right", left.data)
    bpy.context.scene.collection.objects.link(right)
    right.location, right.scale = (-.6, 0, .3), (-1, .5, 1.5)
    for obj, name in ((body, "skin"), (left, "metal")):
        obj.data.materials.append(bpy.data.materials.new(name))
    # Only one half is modelled; the modifier makes the other one.
    bpy.ops.mesh.primitive_cube_add(size=.1, location=(.2, .5, .3))
    horns = bpy.context.object
    horns.name = "horns"
    horns.data.transform(Matrix.Translation((.1, 0, 0)))
    horns.modifiers.new("Mirror", "MIRROR")
    bpy.ops.mesh.primitive_cube_add(size=.1)
    tilted = bpy.context.object
    tilted.name, tilted.parent = "tilted", left
    tilted.location, tilted.rotation_euler = (0, .3, 0), (.6, .3, 0)
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(sandbox / "source.blend"))
    applied = bpy.data.meshes.new_from_object(horns.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    horns.modifiers.clear()
    horns.data = applied
    (sandbox / "before.json").write_text(json.dumps(snapshot()), encoding="utf-8")
    bpy.ops.export_scene.gltf(filepath=str(sandbox / "asset.glb"), export_format="GLB")


def rig(sandbox):
    """What the bridge returns: the joined copy with an armature and weights."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(sandbox / "joined.glb"))
    copies = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    assert len(copies) == 1, "The rigger must receive exactly one mesh object"
    data = bpy.data.armatures.new("skeleton")
    armature = bpy.data.objects.new("skeleton", data)
    bpy.context.scene.collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    for name, x in (("middle", 0), ("plus", .6), ("minus", -.6)):
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = (x, 0, .1), (x, 0, .5)
        if name != "middle":
            bone.parent = data.edit_bones["middle"]
    bpy.ops.object.mode_set(mode="OBJECT")
    copy = copies[0]
    groups = {name: copy.vertex_groups.new(name=name) for name in ("middle", "plus", "minus")}
    for vertex in copy.data.vertices:
        x = (copy.matrix_world @ vertex.co).x
        groups["plus" if x > .4 else "minus" if x < -.4 else "middle"].add([vertex.index], 1, "REPLACE")
    copy.parent = armature
    # Some riggers put the skeleton below a turned and scaled scene node and the vertices in its space.
    holder = bpy.data.objects.new("scene", None)
    bpy.context.scene.collection.objects.link(holder)
    holder.location, holder.rotation_euler.z, holder.scale = (.4, .1, -.2), 1.1, (1.7,) * 3
    bpy.context.view_layer.update()
    armature.data.transform(holder.matrix_world.inverted())
    copy.data.transform(holder.matrix_world.inverted())
    armature.parent = holder
    copy.modifiers.new("Armature", "ARMATURE").object = armature
    bpy.ops.export_scene.gltf(filepath=str(sandbox / "rigged.glb"), export_format="GLB")


def verify(sandbox):
    import bpy
    from mathutils import Vector

    bpy.ops.wm.open_mainfile(filepath=str(sandbox / "generated.blend"), load_ui=False)
    before = json.loads((sandbox / "before.json").read_text(encoding="utf-8"))
    after = snapshot()
    assert set(after) == set(before), "Rigging changed the object names"
    for name, original in before.items():
        assert all(after[name][key] == original[key] for key in ("faces", "materials")), name
        assert len(after[name]["world"]) == len(original["world"]) and all(
            abs(a - b) < 2e-5 for p, q in zip(after[name]["world"], original["world"], strict=True) for a, b in zip(p, q, strict=True)
        ), f"Rigging moved {name}"
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    assert len(rigs) == 1 and len(rigs[0].data.bones) == 3
    for name, bone in (("body", "middle"), ("left", "plus"), ("right", "minus"), ("horns", "middle"), ("tilted", "plus")):
        obj = bpy.data.objects[name]
        assert [mod.object for mod in obj.modifiers if mod.type == "ARMATURE"] == rigs
        for vertex in obj.data.vertices:
            assert [(obj.vertex_groups[item.group].name, round(item.weight, 4)) for item in vertex.groups] == [(bone, 1.0)]
    # Moving one bone must move its own object and nothing else.
    turn = rigs[0].matrix_world.to_3x3() @ rigs[0].data.bones["plus"].matrix_local.to_3x3()
    rigs[0].pose.bones["plus"].location = turn.inverted() @ Vector((0, 0, .25))
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for name, original in before.items():
        obj = bpy.data.objects[name].evaluated_get(graph)
        moved = max(abs((obj.matrix_world @ vertex.co)[axis] - original["world"][vertex.index][axis])
                    for vertex in obj.data.vertices for axis in range(3))
        assert abs(moved - (.25 if name in ("left", "tilted") else 0)) < 1e-3, (name, moved)
    (sandbox / "verified.json").write_text(json.dumps({"passed": True, "objects": len(after)}), encoding="utf-8")


def delivered(sandbox):
    """The final GLB, after the character worker: same places, and no object turned inside out."""
    import bpy
    from mathutils import Vector
    from mathutils.kdtree import KDTree

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(sandbox / "delivery" / "asset.glb"), disable_bone_shape=True)
    before = json.loads((sandbox / "before.json").read_text(encoding="utf-8"))
    for name, original in before.items():
        obj = bpy.data.objects[name]
        assert obj.find_armature(), name
        world = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        tree = KDTree(len(original["world"]))
        for index, point in enumerate(original["world"]):
            tree.insert(point, index)
        tree.balance()
        assert max(tree.find(point)[2] for point in world) < 1e-4, f"{name} moved in the delivery"
        assert {tree.find(point)[1] for point in world} == set(range(len(original["world"]))), f"{name} lost geometry"
        # The signed volume is positive when faces point outward, and shading normals must agree with the faces.
        flipped = obj.matrix_world.determinant() < 0
        assert all(obj.data.corner_normals[loop].vector.dot(polygon.normal) > .9
                   for polygon in obj.data.polygons for loop in polygon.loop_indices), f"{name} is shaded from the wrong side"
        obj.data.calc_loop_triangles()
        volume = sum(Vector(world[a]).dot(Vector(world[b]).cross(Vector(world[c])))
                     for a, b, c in (triangle.vertices for triangle in obj.data.loop_triangles))
        assert (volume > 0) != flipped, f"{name} is inside out"
    (sandbox / "delivered.json").write_text(json.dumps({"passed": True}), encoding="utf-8")


def main():
    from asset_auto import local_process
    from asset_auto.pipeline import blender, run_logged
    from asset_auto.settings import executable

    sandbox = ROOT / ".work" / f"rig-parts-smoke-{uuid.uuid4().hex[:8]}"
    sandbox.mkdir(parents=True)

    def step(name):
        run_logged([executable(ROOT, "blender"), "--background", "--factory-startup", "--disable-autoexec",
                    "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", name, str(sandbox)],
                   sandbox / f"{name}.log", cwd=ROOT, runtime="blender")

    step("fixture")
    assert local_process.mesh_objects(sandbox / "asset.glb") == 5
    local_process._rig_parts(ROOT, sandbox, "join", source=sandbox / "asset.glb", output=sandbox / "joined.glb")
    assert local_process.mesh_objects(sandbox / "joined.glb") == 1
    step("rig")
    local_process._rig_parts(ROOT, sandbox, "restore", source=sandbox / "source.blend", rigged=sandbox / "rigged.glb",
                             output=sandbox / "generated.blend")
    step("verify")
    (sandbox / "delivery").mkdir()
    blender(ROOT, {"operation": "import", "source": str(sandbox / "generated.blend"), "output": str(sandbox / "delivery"),
                   "triangle_budget": 12000, "target_height": None, "character": True, "require_rig": True,
                   "require_animation": False, "part_previews": False}, sandbox / "delivery")
    step("delivered")
    print(json.dumps(json.loads((sandbox / "verified.json").read_text(encoding="utf-8")) | {
        "artifacts": str(sandbox), "scope": "synthetic objects and rig; not learned rigging quality"}))


if __name__ == "__main__":
    if "--" in sys.argv:
        action, folder = sys.argv[sys.argv.index("--") + 1:]
        {"fixture": fixture, "rig": rig, "verify": verify, "delivered": delivered}[action](Path(folder))
    else:
        main()
