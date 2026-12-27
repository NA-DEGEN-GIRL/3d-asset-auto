"""Apply SOMA world rotations to an observed humanoid mapping in Blender.

Executed by the existing trusted authoring worker with an AuthoringContext.
No remeshing, skin replacement, or deletion of existing clips is performed.
"""

import hashlib
import json
import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

ALIGNMENT_CHILDREN = {
    "Hips": ("Spine1", "Spine2", "Chest"), "Spine1": ("Spine2", "Chest"),
    "Spine2": ("Chest",), "Chest": ("Neck1", "Neck2", "Head"), "Neck1": ("Neck2", "Head"),
    "Neck2": ("Head",), "Head": ("HeadEnd",),
    **{side + part: (side + child,) for side in ("Left", "Right") for part, child in (
        ("Shoulder", "Arm"), ("Arm", "ForeArm"), ("ForeArm", "Hand"),
        ("Hand", "HandMiddle1"), ("Leg", "Shin"), ("Shin", "Foot"), ("Foot", "ToeBase"))},
}


LEG = (("Leg", "Shin"), ("Shin", "Foot"))
# Arms and legs must point where the source points. These carry the character's own bearing instead, such as a
# hunched back, a head held forward or turned-out feet, and only receive the source's movement.
POSTURE = {"Hips", "Spine1", "Spine2", "Chest", "Neck1", "Neck2", "Head", "LeftShoulder", "RightShoulder", "LeftFoot", "RightFoot"}


def leg_length(points, index):
    """Both legs together, hip to ankle, averaged over any leading frames."""
    return sum(float(np.linalg.norm(points[..., index[side + b], :] - points[..., index[side + a], :], axis=-1).mean())
               for side in ("Left", "Right") for a, b in LEG)


def rotation_matrices(vectors):
    angle = np.linalg.norm(vectors, axis=-1)[..., None, None]
    x, y, z = np.moveaxis(vectors / np.maximum(angle[..., 0], 1e-12), -1, 0)
    zero = np.zeros_like(x)
    cross = np.stack([zero, -z, y, z, zero, -x, -y, x, zero], -1).reshape(*x.shape, 3, 3)
    return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * (cross @ cross)


def load_motion(folder):
    """World rotations against the standard T-pose, pelvis path and frame rate, whatever engine made them."""
    exported = folder / "motion-data.json"
    if exported.is_file():
        data = json.loads(exported.read_text(encoding="utf-8"))
        names, neutral = data["joint_names"], np.array(data["neutral_joints"], dtype=float)
        rotations, roots, fps = np.array(data["global_rotations"], dtype=float), np.array(data["root_positions"], dtype=float), data["fps"]
        legs, engine = None, "joint matrices"
    else:
        # GEM-X stores axis-angle joint rotations in the same joint order, the pelvis first.
        skeleton = json.loads((folder / "soma77.json").read_text(encoding="utf-8"))
        names, neutral, parents = skeleton["joint_names"], np.array(skeleton["neutral_joints"], dtype=float), skeleton["parents"]
        with np.load(folder / "motion.npz", allow_pickle=False) as arrays:
            roots, fps = arrays["world_transl"][0].astype(float), float(arrays["fps"])
            turns = np.concatenate([arrays["world_global_orient"][0].reshape(len(roots), 1, 3),
                                    arrays["world_body_pose"][0].reshape(len(roots), len(names) - 1, 3)], 1)
        rotations = rotation_matrices(turns.astype(float))
        for joint, parent in enumerate(parents):
            if parent >= 0:
                rotations[:, joint] = rotations[:, parent] @ rotations[:, joint]
        # Someone facing the camera looks along -Z there; here that person looks straight ahead, along +Z.
        half_turn = np.diag([-1.0, 1.0, -1.0])
        rotations, roots = half_turn @ rotations, roots @ half_turn
        legs, engine = None, "axis-angle body parameters"
        preview = folder / "motion-preview.json"
        if preview.is_file():
            # The filmed person is rarely as tall as the standard skeleton; the pelvis height belongs to that person.
            legs = leg_length(np.array(json.loads(preview.read_text(encoding="utf-8"))["positions"], dtype=float),
                              {name: index for index, name in enumerate(names)})
    if not (np.isfinite(rotations).all() and np.isfinite(roots).all() and np.isfinite(neutral).all()):
        raise ValueError("Non-finite source motion")
    if legs is not None and not legs > 1e-3:
        raise ValueError("The source person's joint positions give no leg length")
    if roots.shape != (len(roots), 3) or neutral.shape != (len(names), 3) or rotations.shape != (len(roots), len(names), 3, 3) or len(roots) < 2 or not 1 <= fps <= 120:
        raise ValueError("Invalid motion timing or joint count")
    return {"names": names, "neutral": neutral, "rotations": rotations, "roots": roots, "fps": fps,
            "legs": legs, "format": engine}


def turn_start(motion, wanted):
    """Turn the whole clip about the vertical so that the hips start at the wanted angle from straight ahead."""
    index = {name: i for i, name in enumerate(motion["names"])}
    across = motion["rotations"][0, index["Hips"]] @ (motion["neutral"][index["LeftLeg"]] - motion["neutral"][index["RightLeg"]])
    heading = math.degrees(math.atan2(-across[2], across[0]))
    if wanted is None:
        return heading, 0.0
    turn = math.radians(wanted - heading)
    yaw = np.array([[math.cos(turn), 0, math.sin(turn)], [0, 1, 0], [-math.sin(turn), 0, math.cos(turn)]])
    pivot = motion["roots"][0] * (1, 0, 1)
    motion["rotations"] = yaw @ motion["rotations"]
    motion["roots"] = (motion["roots"] - pivot) @ yaw.T + pivot
    return heading, math.degrees(turn)


def retarget(context):
    if len(context.armatures) != 1:
        raise ValueError("Motion transfer requires exactly one humanoid armature")
    rig = context.armatures[0]
    options = context.parameters
    mapping = options["bone_map"]
    motion = load_motion(context.output)
    source_heading, turned = turn_start(motion, options.get("start_heading_degrees"))
    source_names = motion["names"]
    source_index = {name: index for index, name in enumerate(source_names)}
    if len(source_names) != len(source_index) or set(mapping) - set(source_names):
        raise ValueError("Mapping contains unknown or ambiguous SOMA joint names")
    if set(mapping.values()) - set(rig.data.bones.keys()):
        raise ValueError("Mapping contains target bones absent from the authoring scene")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Map each target bone only once")
    context.reset_pose()
    if rig.constraints or any(bone.constraints for bone in rig.pose.bones):
        raise ValueError("Bake or resolve target rig constraints before direct rotation retargeting")
    scale = rig.matrix_world.to_scale()
    if min(scale) <= 0 or rig.matrix_world.determinant() <= 0 or max(scale) - min(scale) > 1e-4 * max(scale):
        raise ValueError("Target armature must have positive uniform world scale")
    for name in mapping.values():
        if not rig.data.bones[name].use_inherit_rotation or rig.data.bones[name].inherit_scale != "FULL":
            raise ValueError("Retargeting currently requires standard inherited bone transforms")
    hips = rig.data.bones[mapping["Hips"]]
    if hips.parent and hips.use_connect:
        raise ValueError("Blender ignores movement of a connected bone; disconnect the mapped Hips bone from its parent first")
    for side in ("Left", "Right"):
        for parent, child in (("Leg", "Shin"), ("Shin", "Foot"), ("Arm", "ForeArm"), ("ForeArm", "Hand")):
            if rig.data.bones[mapping[side + parent]] not in rig.data.bones[mapping[side + child]].parent_recursive:
                raise ValueError("Mapped limb order does not follow the observed target hierarchy")
    neutral = [Vector(point) for point in motion["neutral"]]
    # SOMA is Y-up/+Z-forward; the rest of this authoring pipeline is Z-up.
    yaw = {"-y": 0, "+x": math.pi / 2, "+y": math.pi, "-x": -math.pi / 2}[options["forward_axis"]]
    axes = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(math.pi / 2, 3, "X")
    rig_rotation = rig.matrix_world.to_quaternion().to_matrix()
    source_to_rig = rig_rotation.inverted() @ axes
    ordered = sorted(rig.data.bones, key=lambda bone: len(bone.parent_recursive))
    rest = {bone.name: bone.matrix_local.to_quaternion().to_matrix() for bone in ordered}
    calibrated, calibration_angles, adjustments = {}, {}, {}
    for source, target in sorted(mapping.items(), key=lambda item: len(rig.data.bones[item[1]].parent_recursive)):
        child = next((name for name in ALIGNMENT_CHILDREN.get(source, ()) if name in mapping), None)
        adjustment = Quaternion()
        if source in POSTURE and options.get("keep_posture", True):
            pass
        elif child is not None:
            target_direction = rig.data.bones[mapping[child]].head_local - rig.data.bones[target].head_local
            desired_direction = source_to_rig @ (neutral[source_index[child]] - neutral[source_index[source]])
            if min(target_direction.length, desired_direction.length) < 1e-6:
                raise ValueError("Mapped reference joints coincide; inspect the rig mapping")
            adjustment = target_direction.rotation_difference(desired_direction)
        else:
            # Unmapped terminal anatomy supplies no second reference vector.
            # Carry the parent's reference adjustment instead of leaving an
            # A-pose wrist behind when the forearm is aligned to a T-pose.
            ancestor = next((bone.name for bone in rig.data.bones[target].parent_recursive
                             if bone.name in adjustments), None)
            if ancestor is not None:
                adjustment = adjustments[ancestor].copy()
        adjustments[target] = adjustment
        calibrated[target] = adjustment.to_matrix() @ rest[target]
        calibration_angles[target] = math.degrees(adjustment.angle)
    source_legs = motion["legs"] or leg_length(motion["neutral"], source_index)
    target_legs = sum((rig.data.bones[mapping[side + b]].head_local - rig.data.bones[mapping[side + a]].head_local).length
                      for side in ("Left", "Right") for a, b in LEG)
    motion_scale = target_legs / source_legs
    if not math.isfinite(motion_scale) or motion_scale <= 0:
        raise ValueError("Cannot derive a positive motion scale from mapped leg lengths")
    rotations, positions = motion["rotations"], motion["roots"]
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    source_duration = (len(rotations) - 1) / motion["fps"]
    # Blender's sampled GLB exporter uses whole scene frames. Round the span
    # and preserve both endpoint poses instead of silently truncating a fractional end.
    target_span = max(1, round(source_duration * fps))
    import blender_character_worker as character

    floor, _ = character.evaluated_bounds()
    root_bone = rig.data.bones[mapping["Hips"]]
    # SOMA neutral joints are pelvis-centered, but generated roots are heights
    # above the ground. Subtract the target's existing pelvis height only once.
    target_rest_height = (rig.matrix_world @ root_bone.head_local).z - floor.z
    # Legs scale with leg length, feet do not: big feet on short legs would sink into the floor.
    source_size = source_legs / leg_length(motion["neutral"], source_index)
    ankle_correction = 0.0
    if "LeftToeEnd" in source_index:
        target_ankle = sum((rig.matrix_world @ rig.data.bones[mapping[side + "Foot"]].head_local).z - floor.z
                           for side in ("Left", "Right")) / 2
        source_ankle = sum(neutral[source_index[side + "Foot"]].y - neutral[source_index[side + "ToeEnd"]].y
                           for side in ("Left", "Right")) / 2 * source_size
        ankle_correction = target_ankle - source_ankle * motion_scale * scale.x
    # Rigs put the pelvis joint at different heights above the hip joints; without this all steps float or sink.
    target_hips = target_rest_height + floor.z - sum(
        (rig.matrix_world @ rig.data.bones[mapping[side + "Leg"]].head_local).z for side in ("Left", "Right")) / 2
    source_hips = (neutral[source_index["Hips"]].y - sum(
        neutral[source_index[side + "Leg"]].y for side in ("Left", "Right")) / 2) * source_size
    hip_correction = target_hips - source_hips * motion_scale * scale.x
    source_rest_height = (target_rest_height - ankle_correction - hip_correction) / (motion_scale * scale.x)
    initial_root = Vector(positions[0])
    action = context.new_action(rig, options["clip_name"])
    by_target = {target: source_index[source] for source, target in mapping.items()}
    previous_quaternions = {}
    for index, (source_rotations, root_position) in enumerate(zip(rotations, positions, strict=True)):
        frame = 1 + index * target_span / (len(rotations) - 1)
        global_pose = {}
        for bone in ordered:
            parent_pose = global_pose[bone.parent.name] if bone.parent else Matrix.Identity(3)
            parent_rest = rest[bone.parent.name] if bone.parent else Matrix.Identity(3)
            local_rest = parent_rest.inverted() @ rest[bone.name]
            if bone.name in by_target:
                source_rotation = Matrix(source_rotations[by_target[bone.name]])
                desired = source_to_rig @ source_rotation @ source_to_rig.inverted() @ calibrated[bone.name]
                basis = local_rest.inverted() @ parent_pose.inverted() @ desired
                quaternion = basis.to_quaternion().normalized()
                if bone.name in previous_quaternions and quaternion.dot(previous_quaternions[bone.name]) < 0:
                    quaternion.negate()
                previous_quaternions[bone.name] = quaternion.copy()
                pose_bone = rig.pose.bones[bone.name]
                pose_bone.rotation_mode = "QUATERNION"
                pose_bone.rotation_quaternion = quaternion
                pose_bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)
                global_pose[bone.name] = desired
            else:
                global_pose[bone.name] = parent_pose @ local_rest
        delta = Vector(root_position)
        delta.y -= source_rest_height
        delta.x, delta.z = (0, 0) if options["in_place"] else (
            root_position[0] - initial_root.x, root_position[2] - initial_root.z)
        delta = source_to_rig @ delta * motion_scale
        parent_pose = global_pose[root_bone.parent.name] if root_bone.parent else Matrix.Identity(3)
        parent_rest = rest[root_bone.parent.name] if root_bone.parent else Matrix.Identity(3)
        local_rest = parent_rest.inverted() @ rest[root_bone.name]
        rig.pose.bones[root_bone.name].location = local_rest.inverted() @ parent_pose.inverted() @ delta
        rig.pose.bones[root_bone.name].keyframe_insert("location", frame=frame, group=root_bone.name)
    from blender_authoring_tools import action_curves

    for _slot, curve in action_curves(action):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    context.stash_action(rig)
    signature = [{"name": bone.name, "parent": bone.parent.name if bone.parent else None,
                  "rest": [list(row) for row in bone.matrix_local]} for bone in ordered]
    report = {"bone_map": mapping, "forward_axis": options["forward_axis"], "motion_scale": motion_scale,
              "target_rest_height_m": target_rest_height, "ankle_correction_m": ankle_correction,
              "hip_correction_m": hip_correction, "reference_floor_z_m": floor.z,
              "rig_signature": hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest(),
              "reference_alignment_degrees": calibration_angles,
              "unmapped_target_bones": sorted(set(rest) - set(mapping.values())),
              "frames": len(rotations), "source_fps": motion["fps"], "source_format": motion["format"],
              "source_leg_length": "measured from the source person" if motion["legs"] else "standard skeleton",
              "source_start_heading_degrees": source_heading, "applied_turn_degrees": turned, "target_scene_fps": fps,
              "source_duration_seconds": source_duration, "target_duration_seconds": target_span / fps,
              "duration_rounding_seconds": target_span / fps - source_duration,
              "in_place": options["in_place"], "retarget_solver": "mapped world rotations with reference alignment",
              "contact_review": "pending", "visual_review": "pending"}
    (context.output / "retarget-map.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if "context" in globals():
    retarget(globals()["context"])
