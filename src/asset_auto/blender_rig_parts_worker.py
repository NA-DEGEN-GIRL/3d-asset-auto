"""Rig a model made of several objects with a rigger that accepts only one mesh.

"join" writes a plain one-mesh copy for the rigger. "restore" puts the returned
skeleton and weights back on the untouched original objects, so names, materials
and separate parts survive. Runs inside Blender with one JSON request file.
"""

import json
import sys

import bpy
from mathutils import Matrix
from mathutils.kdtree import KDTree


def meshes():
    # Hidden objects are not part of the delivered GLB either.
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.data.polygons and obj.visible_get()]


def apply_modifiers(parts):
    """The rigger saw the evaluated shape, such as both halves of a mirrored object; give the originals the same one."""
    graph = bpy.context.evaluated_depsgraph_get()
    shapes = {obj: bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
              for obj in parts if obj.modifiers or obj.data.shape_keys}
    for obj, shape in shapes.items():
        obj.modifiers.clear()
        name, obj.data = obj.data.name, shape
        shape.name = name


def move_mirror_into_shape(obj):
    """glTF ignores the object transform of a skinned mesh, so a mirrored object would arrive with its faces inside out."""
    mesh, mirror, place = obj.data, Matrix.Diagonal((-1, 1, 1, 1)), obj.matrix_world.copy()
    normals = {(polygon.index, mesh.loops[loop].vertex_index): mirror.to_3x3() @ mesh.corner_normals[loop].vector
               for polygon in mesh.polygons for loop in polygon.loop_indices} if mesh.has_custom_normals else None
    mesh.transform(mirror)
    mesh.flip_normals()
    if normals:
        mesh.normals_split_custom_set([normals[polygon.index, mesh.loops[loop].vertex_index]
                                       for polygon in mesh.polygons for loop in polygon.loop_indices])
    obj.matrix_world = place @ mirror


def nearest(points):
    tree = KDTree(len(points))
    for index, point in enumerate(points):
        tree.insert(point, index)
    tree.balance()
    return tree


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
    apply_modifiers(parts)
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
    # The rig may hang below a transformed parent that is removed with the rest of the copy.
    placed = rig.matrix_world.copy()
    rig.parent = None
    rig.matrix_world = placed
    bpy.context.view_layer.update()
    tree = nearest(points)
    size = max((max(p[axis] for p in points) - min(p[axis] for p in points)) for axis in range(3))
    places = {obj: obj.matrix_world.copy() for obj in parts}
    originals = nearest([obj.matrix_world @ vertex.co for obj in parts for vertex in obj.data.vertices])
    farthest = max(originals.find(point)[2] for point in points)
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
        obj.parent = rig
        obj.matrix_world = places[obj]
        obj.modifiers.new("Armature", "ARMATURE").object = rig
    if farthest > size * 1e-3:
        raise ValueError(f"The rigged copy differs from the original objects: a point is {farthest:.4f} m away")
    bpy.context.view_layer.update()
    for obj, place in places.items():
        # An object cannot hold the shear of a stretched and turned parent, so its shape takes the difference.
        change = obj.matrix_world.inverted() @ place
        if any(abs(change[row][column] - (row == column)) > 1e-5 for row in range(3) for column in range(4)):
            obj.data.transform(change)
        if place.determinant() < 0:
            move_mirror_into_shape(obj)
    for obj in added:
        if obj is not rig and obj not in rig.children_recursive or obj in skins:
            bpy.data.objects.remove(obj)
    bpy.ops.wm.save_as_mainfile(filepath=request["output"], copy=True, compress=True)
    print(f"RIG PARTS {len(parts)} objects, farthest match {farthest:.6f} m")


if __name__ == "__main__":
    with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as stream:
        asked = json.load(stream)
    {"join": join, "restore": restore}[asked["action"]](asked)
