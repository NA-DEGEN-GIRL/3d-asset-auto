"""Script for `blender-edit`: take over a refined GLB as a new revision of the model it started from."""

import bpy

for obj in list(bpy.context.scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.outliner.orphans_purge(do_recursive=True)
bpy.ops.import_scene.gltf(filepath=context.parameters["glb"])  # noqa: F821 - injected by the authoring worker
