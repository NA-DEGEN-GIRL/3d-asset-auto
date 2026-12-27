"""Real Blender join/restore smoke for rigging a model of several objects; a synthetic rig stands in for the bridge."""

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def snapshot():
    import bpy

    return {obj.name: {"world": [[round(value, 5) for value in obj.matrix_world @ vertex.co] for vertex in obj.data.vertices],
                       "polygons": [list(polygon.vertices) for polygon in obj.data.polygons],
                       "uv": [[list(point.uv) for point in layer.data] for layer in obj.data.uv_layers],
                       "materials": [material.name for material in obj.data.materials]}
            for obj in bpy.context.scene.objects if obj.type == "MESH"}


def fixture(sandbox):
    """Three separate objects: moved, scaled and mirrored, two of them sharing one mesh."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=.3, location=(0, 0, .3))
    body = bpy.context.object
    body.name = "body"
    bpy.ops.mesh.primitive_cube_add(size=.2, location=(.6, 0, .3))
    left = bpy.context.object
    left.name, left.scale = "left", (1, .5, 1.5)
    right = bpy.data.objects.new("right", left.data)
    bpy.context.scene.collection.objects.link(right)
    right.location, right.scale = (-.6, 0, .3), (-1, .5, 1.5)
    for obj, name in ((body, "skin"), (left, "metal")):
        obj.data.materials.append(bpy.data.materials.new(name))
    bpy.context.view_layer.update()
    (sandbox / "before.json").write_text(json.dumps(snapshot()), encoding="utf-8")
    bpy.ops.wm.save_as_mainfile(filepath=str(sandbox / "source.blend"))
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
    copy.modifiers.new("Armature", "ARMATURE").object = armature
    bpy.ops.export_scene.gltf(filepath=str(sandbox / "rigged.glb"), export_format="GLB")


def verify(sandbox):
    import bpy

    bpy.ops.wm.open_mainfile(filepath=str(sandbox / "generated.blend"), load_ui=False)
    before = json.loads((sandbox / "before.json").read_text(encoding="utf-8"))
    after = snapshot()
    assert after == before, "Rigging changed the names, shape, UVs or materials of the original objects"
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    assert len(rigs) == 1 and len(rigs[0].data.bones) == 3
    for name, bone in (("body", "middle"), ("left", "plus"), ("right", "minus")):
        obj = bpy.data.objects[name]
        assert [mod.object for mod in obj.modifiers if mod.type == "ARMATURE"] == rigs
        for vertex in obj.data.vertices:
            assert [(obj.vertex_groups[item.group].name, round(item.weight, 4)) for item in vertex.groups] == [(bone, 1.0)]
    # Moving one bone must move its own object and nothing else.
    rigs[0].pose.bones["plus"].location.y = .25
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for name, original in before.items():
        obj = bpy.data.objects[name].evaluated_get(graph)
        moved = max(abs((obj.matrix_world @ vertex.co)[axis] - original["world"][vertex.index][axis])
                    for vertex in obj.data.vertices for axis in range(3))
        assert abs(moved - (.25 if name == "left" else 0)) < 1e-3, (name, moved)
    (sandbox / "verified.json").write_text(json.dumps({"passed": True, "objects": len(after)}), encoding="utf-8")


def main():
    from asset_auto import local_process
    from asset_auto.pipeline import run_logged
    from asset_auto.settings import executable

    sandbox = ROOT / ".work" / f"rig-parts-smoke-{uuid.uuid4().hex[:8]}"
    sandbox.mkdir(parents=True)

    def step(name):
        run_logged([executable(ROOT, "blender"), "--background", "--factory-startup", "--disable-autoexec",
                    "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", name, str(sandbox)],
                   sandbox / f"{name}.log", cwd=ROOT, runtime="blender")

    step("fixture")
    assert local_process.mesh_objects(sandbox / "asset.glb") == 3
    local_process._rig_parts(ROOT, sandbox, "join", source=sandbox / "asset.glb", output=sandbox / "joined.glb")
    assert local_process.mesh_objects(sandbox / "joined.glb") == 1
    step("rig")
    local_process._rig_parts(ROOT, sandbox, "restore", source=sandbox / "source.blend", rigged=sandbox / "rigged.glb",
                             output=sandbox / "generated.blend")
    step("verify")
    print(json.dumps(json.loads((sandbox / "verified.json").read_text(encoding="utf-8")) | {
        "artifacts": str(sandbox), "scope": "synthetic objects and rig; not learned rigging quality"}))


if __name__ == "__main__":
    if "--" in sys.argv:
        action, folder = sys.argv[sys.argv.index("--") + 1:]
        {"fixture": fixture, "rig": rig, "verify": verify}[action](Path(folder))
    else:
        main()
