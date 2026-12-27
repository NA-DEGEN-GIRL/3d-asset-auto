"""Put human motion from comfy-bridge on an existing rig, as a new resumable revision.

The bridge extracts motion from a video (GEM-X), writes it from text (Kimodo) or
returns an earlier motion job. This module only transfers it. The result is a
draft: judging and changing it stays with the agent.
"""

import shutil
from pathlib import Path

from filelock import FileLock

from . import authoring, comfy_bridge, pipeline
from .models import AssetSpec, MotionRequest
from .settings import executable
from .store import Store, child, read_json, write_json

SKELETON = Path(__file__).with_name("soma77.json")
SOMA_PARENTS = {name: None if parent < 0 else read_json(SKELETON)["joint_names"][parent]
                for name, parent in zip(*(read_json(SKELETON)[key] for key in ("joint_names", "parents")), strict=True)}
SOMA_JOINTS = frozenset(SOMA_PARENTS)
REQUIRED_JOINTS = {"Hips", "Chest", "Head", "LeftArm", "LeftForeArm", "LeftHand", "RightArm",
                   "RightForeArm", "RightHand", "LeftLeg", "LeftShin", "LeftFoot", "RightLeg",
                   "RightShin", "RightFoot"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}
MOTION_TASKS = ("gemx", "kimodo", "transition")
# GEM-X has no motion-data.json; its joint positions carry the body size of the filmed person.
MOTION_FILES = ("motion.npz", "motion-data.json", "motion-preview.json", "motion.bvh")


def task(request, video=None):
    """The bridge call for this request; unset options keep the bridge's own defaults."""
    if request.job_id:
        return None
    if request.video:
        return ["gemx", str(video), "--camera", request.camera]
    if request.transition:
        chosen = request.transition
        arguments = ["transition", chosen.from_job, chosen.to_job, "--engine", chosen.engine]
        for name in ("end_frame", "start_frame", "placement", "seconds", "prompt"):
            if getattr(chosen, name) is not None:
                arguments += ["--" + name.replace("_", "-"), str(getattr(chosen, name))]
        return arguments
    arguments = ["kimodo", request.prompt]
    for name, value in (("seconds", request.duration_seconds), ("steps", request.diffusion_steps), ("seed", request.seed)):
        if value is not None:
            arguments += [f"--{name}", str(value)]
    return arguments


def plan(root, request: MotionRequest):
    _source, manifest, digest = pipeline.completed_source(root, request.asset_id, request.revision)
    rigging = manifest["inspection"].get("rigging", {})
    rigs = rigging.get("armatures", [])
    if len(rigs) != 1 or not rigging.get("weighted_vertices"):
        raise ValueError("Motion transfer requires one existing humanoid armature with weighted mesh vertices")
    if rigging.get("unweighted_vertices"):
        raise ValueError("Repair unweighted mesh vertices before transferring motion")
    names = {bone["name"] for bone in rigs[0]["bones"]}
    if missing := REQUIRED_JOINTS - set(request.bone_map):
        raise ValueError(f"Supply observed SOMA-to-target mapping for {sorted(missing)}")
    if unknown := set(request.bone_map) - SOMA_JOINTS:
        raise ValueError(f"Unknown SOMA joints in mapping: {sorted(unknown)}")
    if missing := set(request.bone_map.values()) - names:
        raise ValueError(f"Mapped target bones do not exist: {sorted(missing)}")
    parents = {bone["name"]: bone.get("parent") for bone in rigs[0]["bones"]}
    for descendant in request.bone_map:
        # Every mapped joint, optional ones too, must sit below its nearest mapped SOMA ancestor.
        ancestor = SOMA_PARENTS[descendant]
        while ancestor is not None and ancestor not in request.bone_map:
            ancestor = SOMA_PARENTS[ancestor]
        if ancestor is None:
            continue
        current, seen = parents[request.bone_map[descendant]], set()
        while current is not None and current != request.bone_map[ancestor]:
            if current in seen or current not in parents:
                raise ValueError("Target rig hierarchy is incomplete or cyclic")
            seen.add(current)
            current = parents[current]
        if current is None:
            raise ValueError(f"Mapped {ancestor}/{descendant} order does not follow target hierarchy")
    clips = {clip["name"] for clip in manifest["inspection"].get("animations", {}).get("clips", [])}
    if request.clip_name in clips:
        raise ValueError("Clip name already exists; choose a new name or explicitly edit the existing clip")
    video = pipeline.input_path(root, request.video, VIDEO_SUFFIXES) if request.video else None
    client = comfy_bridge.capability(root)
    executable(root, "blender")
    return {"asset_id": request.asset_id, "revision": request.revision, "source_sha256": digest,
            "client": client, "ready": client["available"], "task": (task(request, video) or ["recorded job"])[0],
            "sends_input_to": "the operator's own Comfy3D gateway", "paid": False,
            "target_rig": rigs[0]["name"], "bone_map": request.bone_map,
            "unmapped_target_bones": sorted(names - set(request.bone_map.values())),
            "preserved_clips": sorted(clips), "new_clip": request.clip_name,
            "limitations": ["Humanoid rotation transfer with reference alignment; not a general IK retarget solver.",
                            "Looping, object contact and target foot placement need separate review/correction."]}


def validate_resume(root, asset_id, revision):
    out = child(root / ".assets", asset_id, revision)
    record = read_json(out / "motion-request.json")
    if record.get("operation") != "motion":
        raise ValueError("This revision was not started by motion")
    request = MotionRequest.model_validate(record["request"])
    if request.asset_id != asset_id or record.get("revision") != revision:
        raise ValueError("Saved motion does not match this asset/revision")
    if record.get("binding_sha256") != authoring.binding(record):
        raise ValueError("Saved motion request binding changed")
    authoring.verify_inputs(root, out, record)
    return record


def generate(root, request: MotionRequest, *, on_revision=None):
    checked = plan(root, request)
    source, parent, digest = pipeline.completed_source(root, request.asset_id, request.revision)
    revision, out = Store(root).new_revision(request.asset_id)
    origin = {"asset_id": request.asset_id, "revision": request.revision, "file": "asset.glb"}
    inputs = [authoring.snapshot(source, out, "input.glb", origin=origin, expected=digest),
              authoring.snapshot(source.parent / "source.blend", out, "input.blend",
                                 origin=origin | {"file": "source.blend"}, expected=parent["files"]["source.blend"]["sha256"]),
              authoring.snapshot(Path(__file__).with_name("blender_motion_retarget.py"), out, "retarget.py"),
              authoring.snapshot(SKELETON, out, "soma77.json")]
    if request.video:
        video = pipeline.input_path(root, request.video, VIDEO_SUFFIXES)
        inputs.append(authoring.snapshot(video, out, "motion-video" + video.suffix.lower()))
    record = {"operation": "motion", "asset_id": request.asset_id, "revision": revision,
              "request": request.model_dump(), "inputs": inputs, "plan": checked}
    record["binding_sha256"] = authoring.binding(record)
    write_json(out / "motion-request.json", record)
    if on_revision:
        on_revision({"asset_id": request.asset_id, "revision": revision, "operation": "resume-motion"})
    try:
        return resume(root, request.asset_id, revision)
    except Exception as error:
        raise RuntimeError(f"{error} (asset_id={request.asset_id}, revision={revision}; resume-motion)") from error


def fetch_motion(root, request, out, binding):
    """Bring the motion files of one bridge job beside the request, bound to it."""
    checkpoint = out / comfy_bridge.CHECKPOINT
    if request.job_id and not checkpoint.is_file():
        write_json(checkpoint, {"backend": "comfy-bridge", "task": None, "request_id": request.job_id,
                                "state": "accepted", "adopted": True})
    video = next(out.glob("motion-video.*"), None)
    bridge, folder, receipt = comfy_bridge.run_task(root, out, task(request, video), resume_with="resume-motion")
    if bridge["task"] not in MOTION_TASKS:
        raise ValueError(f"Bridge job {bridge['request_id']} is a {bridge['task']} job, not a motion")
    if request.job_id and bridge["request_id"] != request.job_id:
        raise ValueError("The recorded bridge job is not the one this request names")
    listed = {entry["filename"] for entry in receipt["files"]}
    if "motion.npz" not in listed:
        raise ValueError(f"Bridge job {bridge['request_id']} returned no motion.npz")
    files = []
    for name in MOTION_FILES:
        if name in listed:
            shutil.copy2(comfy_bridge.result_file(folder, receipt, name), out / name)
            files.append({"file": name, "sha256": authoring.sha256(out / name)})
    info = receipt.get("info") or {}
    write_json(out / "motion-inference.json", {
        "binding_sha256": binding, "learned_inference": True, "files": files,
        "frames": info.get("frames"), "fps": info.get("fps"), **comfy_bridge.provenance(bridge)})


def inference_record(out, binding):
    record = read_json(out / "motion-inference.json")
    if record.get("binding_sha256") != binding:
        raise ValueError("Saved motion is not bound to this request")
    if "motion.npz" not in {item["file"] for item in record["files"]}:
        raise ValueError("Motion output inventory is incomplete")
    for item in record["files"]:
        if authoring.sha256(child(out, item["file"])) != item["sha256"]:
            raise ValueError("Saved motion output changed; start a new revision for changes")
    return record


def merge_generated_clip(out, clip_name):
    """Keep original GLB samplers even when its editable Blend uses another FPS."""
    from .animation_merge import merge

    shutil.copyfile(out / "asset.glb", out / "retargeted.glb")
    result = merge(out / "input.glb", [{"path": str(out / "retargeted.glb"), "clips": [clip_name]}],
                   out / "generated.glb")
    write_json(out / "animation-merge.json", result)
    return result


def resume(root, asset_id, revision):
    out = child(root / ".assets", asset_id, revision)
    with FileLock(out / "motion.lock", timeout=0):
        record = validate_resume(root, asset_id, revision)
        if (out / "manifest.json").exists():
            return read_json(out / "manifest.json")
        request = MotionRequest.model_validate(record["request"])
        if not (out / "motion-inference.json").exists():
            fetch_motion(root, request, out, record["binding_sha256"])
        inference = inference_record(out, record["binding_sha256"])
        _, parent, _ = pipeline.completed_source(root, asset_id, request.revision)
        spec = AssetSpec.model_validate(parent["spec"])
        worker = {"authoring": True, "source": str(out / "input.blend"), "output": str(out),
                  "script": str(out / "retarget.py"), "parameters": request.model_dump(),
                  "preserve_animations": True, "require_animation": True, "require_rig": True,
                  "character": True, "target_height": None, "rename_animation": False,
                  "preview_clips": [request.clip_name], "triangle_budget": parent["inspection"]["triangle_budget"],
                  "binding_sha256": record["binding_sha256"]}
        pipeline.blender(root, worker, out)
        merged = merge_generated_clip(out, request.clip_name)
        if (out / "blender.log").is_file():
            shutil.copyfile(out / "blender.log", out / "retarget-blender.log")
        # The authoring checkpoint remains available for export recovery. Inspect
        # the merged bytes without baking the parent's clips a second time.
        delivery = {"operation": "import", "source": str(out / "generated.glb"), "output": str(out),
                    "character": True, "require_rig": True, "require_animation": True,
                    "target_height": None, "rename_animation": False, "preserve_input_glb": True,
                    "preview_clips": [request.clip_name], "triangle_budget": parent["inspection"]["triangle_budget"]}
        pipeline.blender(root, delivery, out)
        if authoring.sha256(out / "asset.glb") != merged["output_sha256"]:
            raise ValueError("Final motion GLB differs from the validated clip merge")
        authoring.verify_inputs(root, out, record)
        inference_record(out, record["binding_sha256"])
        processing = read_json(out / "authoring.json")
        processing.update(provider="local", backend=inference.get("result_engine") or inference["task"], operation="motion",
                          description=request.description, motion_request=request.model_dump(),
                          learned_inference=inference, retarget=read_json(out / "retarget-map.json"),
                          animation_merge=merged,
                          inputs=record["inputs"], binding_sha256=record["binding_sha256"])
        return pipeline.finalize(root, spec, revision, out, parent=request.revision, processing=processing)
