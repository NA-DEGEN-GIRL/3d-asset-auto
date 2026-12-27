"""Rig a model made of several objects with a rigger that accepts only one mesh.

"join" writes a plain one-mesh copy for the rigger. "restore" puts the returned
skeleton and weights back on the untouched original objects, so names, materials
and separate parts survive. Runs inside Blender with one JSON request file.
"""

import json
import sys

import bpy
from mathutils.kdtree import KDTree


def meshes():
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.data.polygons]


def join(request):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=request["source"])
    parts = meshes()
    for obj in parts:
        # Shared data would be moved once per user, and the rigger looks at shape only.
        obj.data = obj.data.copy()
        obj.data.transform(obj.matrix_world)
        if obj.matrix_world.determinant() < 0:
            obj.data.flip_normals()
        obj.data.materials.clear()
    single = bpy.data.objects.new("joined", bpy.data.meshes.new("joined"))
    bpy.context.scene.collection.objects.link(single)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.parent = None
        obj.matrix_world.identity()
        obj.select_set(True)
    single.select_set(True)
    bpy.context.view_layer.objects.active = single
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.ops.object.select_all(action="DESELECT")
    single.select_set(True)
    bpy.ops.export_scene.gltf(filepath=request["output"], export_format="GLB", use_selection=True, export_animations=False)


def restore(request):
    bpy.ops.wm.open_mainfile(filepath=request["source"], load_ui=False)
    parts = meshes()
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=request["rigged"], disable_bone_shape=True)
    added = [obj for obj in bpy.context.scene.objects if obj not in before]
    rigs = [obj for obj in added if obj.type == "ARMATURE"]
    skins = [obj for obj in added if obj.type == "MESH" and obj.vertex_groups]
    if len(rigs) != 1 or not skins:
        raise ValueError("The rigged copy needs exactly one armature and a weighted mesh")
    rig, bones = rigs[0], {bone.name for bone in rigs[0].data.bones}
    weights, points = [], []
    for obj in skins:
        names = [group.name for group in obj.vertex_groups]
        for vertex in obj.data.vertices:
            points.append(obj.matrix_world @ vertex.co)
            weights.append([(names[item.group], item.weight) for item in vertex.groups
                            if item.weight > 0 and names[item.group] in bones])
    tree = KDTree(len(points))
    for index, point in enumerate(points):
        tree.insert(point, index)
    tree.balance()
    size = max((max(p[axis] for p in points) - min(p[axis] for p in points)) for axis in range(3))
    farthest = 0.0
    for obj in parts:
        if obj.data.users > 1:  # Weights live on the mesh, so objects at different places cannot share one.
            obj.data = obj.data.copy()
        obj.vertex_groups.clear()
        groups = {}
        for vertex in obj.data.vertices:
            _, index, distance = tree.find(obj.matrix_world @ vertex.co)
            farthest = max(farthest, distance)
            for name, weight in weights[index]:
                if name not in groups:
                    groups[name] = obj.vertex_groups.new(name=name)
                groups[name].add([vertex.index], weight, "REPLACE")
        world = obj.matrix_world.copy()
        obj.parent = rig
        obj.matrix_world = world
        obj.modifiers.new("Armature", "ARMATURE").object = rig
    if farthest > size * 1e-3:
        raise ValueError(f"The rigged copy moved: a point is {farthest:.4f} m away from its original")
    for obj in added:
        if obj is not rig and obj not in rig.children_recursive or obj in skins:
            bpy.data.objects.remove(obj)
    bpy.ops.wm.save_as_mainfile(filepath=request["output"], copy=True, compress=True)
    print(f"RIG PARTS {len(parts)} objects, farthest match {farthest:.6f} m")


if __name__ == "__main__":
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as stream:
        asked = json.load(stream)
    {"join": join, "restore": restore}[asked["action"]](asked)
