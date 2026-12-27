"""Real Blender motion transfer/clip recovery smoke with synthetic SOMA data; no inference/API."""

import json
import math
import shutil
import sys
import uuid
from pathlib import Path


def fixture(out, yaw):
    import bpy
    from mathutils import Matrix, Vector

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src/asset_auto"))
    import blender_character_worker as character
    from blender_authoring_tools import AuthoringContext, action_curves
    from io_scene_gltf2.blender.com.gltf2_blender_ui import anim_ui_register

    anim_ui_register()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    data = bpy.data.armatures.new("test_skeleton")
    rig = bpy.data.objects.new("test_rig", data)
    bpy.context.scene.collection.objects.link(rig)
    rig.location, rig.scale, rig.rotation_euler.z = (.7, -.2, .3), (1.3,) * 3, yaw
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    definitions = [("Hips", (0, 0, 0), None), ("Chest", (0, .4, 0), "Hips"), ("Head", (0, .7, 0), "Chest")]
    for side, sign in (("Left", 1), ("Right", -1)):
        definitions.extend([(side + "Arm", (.2 * sign, .4, 0), "Chest"),
                            (side + "ForeArm", (.5 * sign, .4, 0), side + "Arm"),
                            (side + "Hand", (.8 * sign, .4, 0), side + "ForeArm"),
                            (side + "Leg", (.15 * sign, 0, 0), "Hips"),
                            (side + "Shin", (.15 * sign, -.45, 0), side + "Leg"),
                            (side + "Foot", (.15 * sign, -.9, 0), side + "Shin")])
    mapping = {name: f"joint_{index}" for index, (name, _, _) in enumerate(definitions)}
    convert = Matrix.Rotation(math.pi / 2, 3, "X")
    for name, point, parent in definitions:
        bone = data.edit_bones.new(mapping[name])
        bone.head = convert @ Vector(point) + Vector((0, 0, 1))
        # A-pose reference plus arbitrary display tails/rolls catch naive local Euler transfer.
        if name.endswith("ForeArm"):
            bone.head.z -= .2
        if name.endswith("Hand"):
            bone.head.z -= .4
        bone.tail = bone.head + Vector((.08, .1, .12))
        bone.roll = .63
        if parent:
            bone.parent = data.edit_bones[mapping[parent]]
    bpy.ops.object.mode_set(mode="OBJECT")
    vertices, faces, assignments = [], [], []
    for name, _, _ in definitions:
        center = rig.data.bones[mapping[name]].head_local
        first = len(vertices)
        vertices.extend(tuple(center[axis] + sign[axis] * .1 for axis in range(3)) for sign in
                        ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                         (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)))
        faces.extend(tuple(first + index for index in face) for face in
                     ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))
        assignments.append((mapping[name], list(range(first, first + 8))))
    mesh = bpy.data.meshes.new("weighted_test_mesh")
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new("weighted_test_mesh", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = rig
    obj.modifiers.new("skin", "ARMATURE").object = rig
    for name, indices in assignments:
        obj.vertex_groups.new(name=name).add(indices, 1, "REPLACE")
    character.capture_preview_defaults()
    context = AuthoringContext(out / "fixture.blend", out, {})
    bpy.context.scene.render.fps = 24
    context.new_action(rig, "existing_idle")
    bone = rig.pose.bones[mapping["Head"]]
    bone.rotation_mode = "QUATERNION"
    for frame, angle in ((0, 0), (24, .2), (48, 0)):
        bone.rotation_quaternion = Matrix.Rotation(angle, 3, "X").to_quaternion()
        bone.keyframe_insert("rotation_quaternion", frame=frame)
    context.stash_action(rig)
    context.reset_pose()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "fixture.blend"))
    # A saved Blend can use a different timebase from the parent delivery GLB.
    # The new motion must not cause that GLB's existing samplers to be rebaked.
    bpy.context.scene.render.fps = 30
    for _, curve in action_curves(bpy.data.actions["existing_idle"]):
        for point in curve.keyframe_points:
            point.co.x *= 30 / 24
            point.handle_left.x *= 30 / 24
            point.handle_right.x *= 30 / 24
        curve.update()
    character.export_character(out / "fixture.glb")
    rotations, positions = [], []
    for index in range(60):
        rotation = Matrix.Rotation(.4 * math.sin(index / 59 * math.pi), 3, "Z")
        rotations.append([[list(row) for row in (rotation if name in ("LeftArm", "LeftForeArm", "LeftHand")
                                               else Matrix.Identity(3))] for name, _, _ in definitions])
        positions.append([0, 1 + .05 * index / 59, .6 * index / 59])
    (out / "motion-data.json").write_text(json.dumps({
        "fps": 30, "joint_names": [name for name, _, _ in definitions],
        "neutral_joints": [point for _, point, _ in definitions],
        "global_rotations": rotations, "root_positions": positions,
    }), encoding="utf-8")
    (out / "map.json").write_text(json.dumps(mapping), encoding="utf-8")


def as_video_motion(out):
    """The same motion as GEM-X would report it: a shorter person, filmed at an angle, as axis-angle arrays."""
    import numpy as np

    data = json.loads((out / "motion-data.json").read_text(encoding="utf-8"))
    skeleton = json.loads((Path(__file__).resolve().parents[1] / "src/asset_auto/soma77.json").read_text(encoding="utf-8"))
    names, frames, size = skeleton["joint_names"], len(data["root_positions"]), .8
    neutral = {name: point[1] for name, point in zip(names, skeleton["neutral_joints"], strict=True)}
    # A real source person: the pelvis joint is well above the hip joints and the toes stand on the floor.
    size_against_standard = size * .9 / (neutral["LeftLeg"] - neutral["LeftFoot"])
    standing = (neutral["Hips"] - neutral["LeftToeEnd"]) * size_against_standard
    turn = math.radians(180 + 35)
    yaw = np.array([[math.cos(turn), 0, math.sin(turn)], [0, 1, 0], [-math.sin(turn), 0, math.cos(turn)]])
    pose = np.zeros((1, frames, 76, 3))
    pose[0, :, names.index("LeftArm") - 1, 2] = [.4 * math.sin(i / 59 * math.pi) for i in range(frames)]
    roots = np.array(data["root_positions"]) * size
    roots[:, 1] += standing - roots[0, 1]
    roots = roots @ yaw.T
    np.savez(out / "motion.npz", world_transl=roots[None], world_global_orient=np.tile([0, turn, 0], (1, frames, 1)),
             world_body_pose=pose.reshape(1, frames, 228), frames=frames, fps=30.0)
    # Only the legs of the filmed person matter here; the fixture's legs are .9 long.
    points = np.zeros((frames, 77, 3))
    for side in ("Left", "Right"):
        for part, height in (("Leg", 0), ("Shin", -.45 * size), ("Foot", -.9 * size)):
            points[:, names.index(side + part), 1] = height
    (out / "motion-preview.json").write_text(json.dumps({"fps": 30, "positions": points.tolist()}), encoding="utf-8")
    (out / "motion-data.json").unlink()


def verify(out, source, options):
    import bpy
    from mathutils import Vector

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src/asset_auto"))
    import blender_character_worker as character
    from blender_authoring_worker import action_fingerprint

    character.load_character(source)
    old = action_fingerprint(bpy.data.actions["existing_idle"])
    character.load_character(out / "authored.blend")
    assert action_fingerprint(bpy.data.actions["existing_idle"]) == old
    for path in (out / "source.blend", out / "asset.glb"):
        character.load_character(path)
        rig = next(obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE")
        assert character.select_preview_clip(options["clip_name"])
        start, end = rig.animation_data.action.frame_range
        fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
        character.frame_at(start / fps)
        hips = rig.matrix_world @ rig.pose.bones[options["bone_map"]["Hips"]].head
        # The source person stands on the floor, so this character's ankles belong at their own standing height.
        for name in ("LeftFoot", "RightFoot"):
            bone = options["bone_map"][name]
            lifted = (rig.matrix_world @ rig.pose.bones[bone].head).z - (rig.matrix_world @ rig.data.bones[bone].head_local).z
            assert abs(lifted) < .004, (path, name, lifted)
        upper = rig.matrix_world @ rig.pose.bones[options["bone_map"]["LeftArm"]].head
        elbow = rig.matrix_world @ rig.pose.bones[options["bone_map"]["LeftForeArm"]].head
        assert abs(upper.z - elbow.z) < .003, "Reference A-pose was not aligned to SOMA T-pose"
        character.frame_at((start + end) / 2 / fps)
        upper = rig.matrix_world @ rig.pose.bones[options["bone_map"]["LeftArm"]].head
        elbow = rig.matrix_world @ rig.pose.bones[options["bone_map"]["LeftForeArm"]].head
        assert abs((elbow - upper).normalized().z - math.sin(.4)) < .02, "The arm is not raised in the middle of the clip"
        character.frame_at(end / fps)
        delta = rig.matrix_world @ rig.pose.bones[options["bone_map"]["Hips"]].head - hips
        expected = Vector((0, 0, .065)) if options["in_place"] else Vector((.78, 0, .065))
        assert (delta - expected).length < .006, (path, delta, expected)
        assert character.select_preview_clip("existing_idle")
        character.frame_at(1)


def main():
    from smoke_local_motion import clip_signatures

    from asset_auto import motion, pipeline
    from asset_auto.settings import executable
    from asset_auto.store import read_json, write_json

    root = Path(__file__).resolve().parents[1]
    sandbox = root / ".work" / ("smoke-motion-" + uuid.uuid4().hex[:8])
    sandbox.mkdir(parents=True)
    blender = executable(root, "blender")
    command = [blender, "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
               "--python", str(Path(__file__).resolve()), "--"]
    checks = []
    for label, yaw, in_place in (("in-place", 0, True), ("travel-x", math.pi / 2, False), ("video-travel-x", math.pi / 2, False)):
        out = sandbox / label
        out.mkdir()
        pipeline.run_logged([*command, "fixture", str(out), str(yaw)], out / "fixture.log",
                            cwd=root, runtime="blender")
        if label.startswith("video"):
            pipeline.run_logged([*command, "video", str(out)], out / "video.log", cwd=root, runtime="blender")
            shutil.copyfile(root / "src/asset_auto/soma77.json", out / "soma77.json")
        options = {"start_heading_degrees": 0, "bone_map": read_json(out / "map.json"), "forward_axis": "-y" if in_place else "+x",
                   "clip_name": "synthetic_transfer", "in_place": in_place}
        shutil.copyfile(root / "src/asset_auto/blender_motion_retarget.py", out / "retarget.py")
        worker = {"authoring": True, "source": str(out / "fixture.blend"), "output": str(out),
                  "script": str(out / "retarget.py"), "parameters": options, "preserve_animations": True,
                  "require_animation": True, "require_rig": True, "preview_clips": [options["clip_name"]],
                  "triangle_budget": 1000}
        pipeline.blender(root, worker, out)
        checkpoint = read_json(out / "authoring-executed.json")
        pipeline.blender(root, worker, out)
        assert read_json(out / "authoring-executed.json") == checkpoint, "Resume reran the authoring script"
        shutil.copyfile(out / "fixture.glb", out / "input.glb")
        before_clips = clip_signatures(out / "input.glb")
        merged = motion.merge_generated_clip(out, options["clip_name"])
        delivery = {"operation": "import", "source": str(out / "generated.glb"), "output": str(out),
                    "character": True, "require_rig": True, "require_animation": True,
                    "target_height": None, "rename_animation": False, "preserve_input_glb": True,
                    "preview_clips": [options["clip_name"]], "triangle_budget": 1000}
        pipeline.blender(root, delivery, out)
        assert motion.authoring.sha256(out / "asset.glb") == merged["output_sha256"]
        assert clip_signatures(out / "asset.glb")["existing_idle"] == before_clips["existing_idle"]
        timing = read_json(out / "retarget-map.json")
        pipeline.run_logged([*command, "verify", str(out), str(out / "fixture.blend"), json.dumps(options)],
                            out / "verify.log", cwd=root, runtime="blender")
        inspection = read_json(out / "inspection.json")
        assert {clip["name"] for clip in inspection["animations"]["clips"]} == {"existing_idle", "synthetic_transfer"}
        assert abs(timing["duration_rounding_seconds"]) <= .5 / timing["target_scene_fps"]
        if label.startswith("video"):
            # The fixture's pelvis joint is level with its hip joints, the source person's is not.
            assert .01 < timing["ankle_correction_m"] < .13 and timing["hip_correction_m"] < -.05, timing
            assert abs(timing["applied_turn_degrees"] + 35) < .5 and "source person" in timing["source_leg_length"], timing
        checks.append(label)
    report = {"passed": True, "sandbox": str(sandbox), "cases": checks,
              "checks": ["A-pose reference alignment with arbitrary bone rolls", "feet keep their standing height", "limb pose in the middle of the clip",
                         "in-place and rotated world-axis travel",
                         "a shorter person filmed at an angle gives the same motion", "existing action fingerprint preserved",
                         "both clips activate in the final GLB and editable Blend", "authoring checkpoint reused",
                         "original GLB samplers remain byte-identical across different Blend/GLB frame rates",
                         "nonintegral frame-rate conversion retains both endpoint poses"],
              "scope": "Synthetic maintenance fixture; not evidence of learned inference or real character quality"}
    write_json(sandbox / "result.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1:]
        if args[0] == "fixture":
            fixture(Path(args[1]), float(args[2]))
        elif args[0] == "video":
            as_video_motion(Path(args[1]))
        else:
            verify(Path(args[1]), Path(args[2]), json.loads(args[3]))
    else:
        main()
