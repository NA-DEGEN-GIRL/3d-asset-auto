"""Motion request, bridge job, immutable checkpoint and interface contracts; no inference."""

import asyncio
import hashlib
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_auto import authoring, cli, comfy_bridge, jobs, motion, pipeline
from asset_auto.models import AssetSpec, MotionRequest
from asset_auto.store import read_json, write_json

JOB = "0123456789abcdef0123456789abcdef"


def request(**changes):
    return MotionRequest.model_validate({
        "asset_id": "person", "revision": "r-original", "video": "wave.mp4",
        "clip_name": "wave", "bone_map": {name: name for name in motion.REQUIRED_JOINTS},
    } | changes)


class MockBridge:
    """Every motion task succeeds; the result files are placeholders, not learned output."""

    def __init__(self, job_task="transition"):
        self.calls, self.tasks = [], {JOB: job_task}

    def __call__(self, root, arguments, *, timeout):
        self.calls.append([str(value) for value in arguments])
        if arguments[0] == "version":
            return {"ok": True, "data": {"version": "9.9.9", "revision": "mock"}}, 0
        if arguments[0] != "fetch":
            request_id = arguments[arguments.index("--request-id") + 1]
            self.tasks[request_id] = arguments[0]
            return {"ok": True, "data": {"id": request_id}}, 0
        task = self.tasks[arguments[1]]
        folder = Path(arguments[arguments.index("--out") + 1]) / arguments[1]
        folder.mkdir(parents=True, exist_ok=True)
        names = {"gemx": ["motion.npz", "motion-info.json", "motion.pt", "motion-preview.json"], "rig": ["rigged.glb"]}.get(
            task, ["motion.npz", "motion.bvh", "motion-data.json"])
        for name in names:
            (folder / name).write_bytes(b"fixture")
        write_json(folder / "receipt.json", {
            "id": arguments[1], "task": task, "status": "completed", "info": {"frames": 60, "fps": 30.0, "engine": "mock " + task},
            "files": [{"filename": name, "sha256": hashlib.sha256(b"fixture").hexdigest(), "bytes": 7} for name in names]})
        return {"ok": True, "data": {"id": arguments[1], "folder": str(folder)}}, 0

    def submissions(self):
        return [call for call in self.calls if call[0] not in ("version", "fetch")]


@pytest.fixture
def bridge(monkeypatch):
    mock = MockBridge()
    monkeypatch.setattr(comfy_bridge, "cli", lambda root: "comfy-bridge")
    monkeypatch.setattr(comfy_bridge, "run_cli", mock)
    return mock


@pytest.fixture
def runtime(tmp_path, monkeypatch, bridge):
    out = tmp_path / ".assets/person/r-original"
    out.mkdir(parents=True)
    data = json.dumps({"asset": {"version": "2.0"}}).encode()
    data += b" " * (-len(data) % 4)
    (out / "asset.glb").write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(data)) +
                                  struct.pack("<I4s", len(data), b"JSON") + data)
    (out / "source.blend").write_bytes(b"source scene")
    parents = {"Hips": None, "Chest": "Hips", "Head": "Chest"}
    for side in ("Left", "Right"):
        parents.update({side + "Arm": "Chest", side + "ForeArm": side + "Arm", side + "Hand": side + "ForeArm",
                        side + "Leg": "Hips", side + "Shin": side + "Leg", side + "Foot": side + "Shin"})
    write_json(out / "manifest.json", {
        "asset_id": "person", "revision": "r-original", "provider": "trellis",
        "spec": AssetSpec(asset_id="person", provider="trellis", image="ref.png").model_dump(),
        "files": {name: {"sha256": authoring.sha256(out / name)} for name in ("asset.glb", "source.blend")},
        "inspection": {"triangle_budget": 12000, "animations": {"clips": [{"name": "idle"}]},
                       "rigging": {"weighted_vertices": 8, "unweighted_vertices": 0,
                                   "armatures": [{"name": "rig", "bones": [{"name": name, "parent": parent}
                                                                            for name, parent in parents.items()]}]}},
    })
    (tmp_path / "wave.mp4").write_bytes(b"video fixture")
    monkeypatch.setattr(motion, "executable", lambda *args: "blender")
    return tmp_path


@pytest.mark.parametrize("change,reason", [
    ({"video": None}, "exactly one motion source"),
    ({"prompt": "A person waves."}, "exactly one motion source"),
    ({"video": None, "job_id": "short"}, "pattern"),
    ({"seed": 3}, "only to a prompt"),
    ({"video": None, "prompt": "  "}, "blank"),
    ({"video": None, "prompt": "waves", "duration_seconds": 11}, "less than or equal"),
    ({"video": None, "prompt": "waves", "camera": "background"}, "only to a video"),
    ({"provider": "tripo"}, "Extra inputs"),
    ({"bone_map": {"Hips": "x", "Chest": "x"}}, "unique"),
])
def test_invalid_request_rejected(change, reason):
    with pytest.raises(ValueError, match=reason):
        request(**change)


@pytest.mark.parametrize("change,reason", [
    ({"clip_name": "idle"}, "already exists"),
    ({"bone_map": {"Hips": "Hips"}}, "observed"),
    ({"bone_map": request().bone_map | {"Invented": "missing"}}, "Unknown SOMA"),
    ({"bone_map": request().bone_map | {"LeftArm": "absent"}}, "do not exist"),
    ({"bone_map": request().bone_map | {"LeftArm": "LeftHand", "LeftHand": "LeftArm"}}, "hierarchy"),
])
def test_plan_rejects_bad_mapping_or_clip_before_inference(runtime, bridge, change, reason):
    with pytest.raises(ValueError, match=reason):
        motion.plan(runtime, request(**change))
    assert len(list((runtime / ".assets/person").iterdir())) == 1 and bridge.calls == []


@pytest.mark.parametrize("change,expected", [
    ({}, ["gemx", "motion-video.mp4", "--camera", "static"]),
    ({"camera": "background"}, ["gemx", "motion-video.mp4", "--camera", "background"]),
    ({"video": None, "prompt": "A person waves."}, ["kimodo", "A person waves."]),
    ({"video": None, "prompt": "A person waves.", "duration_seconds": 4, "seed": 7},
     ["kimodo", "A person waves.", "--seconds", "4.0", "--seed", "7"]),
    ({"video": None, "job_id": JOB}, None),
])
def test_each_source_becomes_one_bridge_task_with_only_stated_options(runtime, bridge, monkeypatch, change, expected):
    monkeypatch.setattr(pipeline, "blender", lambda *args: (_ for _ in ()).throw(RuntimeError("stop before Blender")))
    revisions = []
    with pytest.raises(RuntimeError, match="stop before Blender.*resume-motion"):
        motion.generate(runtime, request(**change), on_revision=revisions.append)
    out = runtime / ".assets/person" / revisions[0]["revision"]
    if expected is None:
        assert bridge.submissions() == [] and [call[1] for call in bridge.calls if call[0] == "fetch"] == [JOB]
    else:
        sent = bridge.submissions()[0]
        if expected[0] == "gemx":
            expected[1] = str(out / expected[1])  # The copy in the revision, so the source cannot change underneath.
        assert sent[:sent.index("--submit-only")] == expected
    record = motion.inference_record(out, read_json(out / "motion-request.json")["binding_sha256"])
    assert record["task"] == (expected or ["transition"])[0] and record["frames"] == 60


def test_a_job_that_is_not_a_motion_is_refused(runtime, monkeypatch):
    monkeypatch.setattr(comfy_bridge, "run_cli", MockBridge(job_task="rig"))
    with pytest.raises(RuntimeError, match="is a rig job, not a motion"):
        motion.generate(runtime, request(video=None, job_id=JOB))


@pytest.mark.parametrize("failure_stage", ["authoring", "delivery"])
def test_recovery_reuses_inference_and_preserves_bound_source(runtime, bridge, monkeypatch, failure_stage):
    calls, revisions = [], []
    def blender(root, worker, out):
        calls.append("blender")
        assert worker["preview_clips"] == ["wave"]
        if not worker.get("authoring"):
            assert worker["preserve_input_glb"] and worker["source"] == str(out / "generated.glb")
            if failure_stage == "delivery" and calls.count("blender") == 2:
                raise RuntimeError("render interrupted")
            (out / "asset.glb").write_bytes(b"merged fixture")
            return
        assert worker["preserve_animations"]
        if failure_stage == "authoring" and calls.count("blender") == 1:
            raise RuntimeError("render interrupted")
        write_json(out / "authoring.json", {"input_animations": {"clips": ["idle"]}})
        write_json(out / "retarget-map.json", {"visual_review": "pending"})

    def merge(out, clip_name):
        calls.append("merge")
        assert clip_name == "wave"
        return {"output_sha256": hashlib.sha256(b"merged fixture").hexdigest()}

    def finish(root, spec, revision, out, **kwargs):
        assert kwargs["parent"] == "r-original"
        assert kwargs["processing"]["backend"] == "mock gemx"
        assert spec.provider == "trellis"
        result = {"asset_id": "person", "revision": revision, "local_processing": kwargs["processing"]}
        write_json(out / "manifest.json", result)
        return result

    monkeypatch.setattr(pipeline, "blender", blender)
    monkeypatch.setattr(motion, "merge_generated_clip", merge)
    monkeypatch.setattr(pipeline, "finalize", finish)
    with pytest.raises(RuntimeError, match="resume-motion"):
        motion.generate(runtime, request(), on_revision=revisions.append)
    revision = revisions[0]["revision"]
    out = runtime / ".assets/person" / revision
    assert not (out / "manifest.json").exists()
    # Blender export recovery remains possible while the gateway is away.
    monkeypatch.setattr(comfy_bridge, "run_cli", lambda *args, **kwargs: pytest.fail("inference must not restart"))
    final = motion.resume(runtime, "person", revision)
    assert motion.resume(runtime, "person", revision) == final
    assert len(bridge.submissions()) == 1
    expected = ["blender", *(["merge", "blender"] if failure_stage == "delivery" else []),
                "blender", "merge", "blender"]
    assert calls == expected
    (out / "input.blend").write_bytes(b"changed source")
    with pytest.raises(ValueError, match="snapshot changed"):
        motion.resume(runtime, "person", revision)


@pytest.mark.parametrize("file", ["motion.npz", "motion-preview.json"])
def test_changed_motion_blocks_export(runtime, monkeypatch, file):
    revisions = []
    monkeypatch.setattr(pipeline, "blender", lambda *args: (_ for _ in ()).throw(RuntimeError("interrupted")))
    with pytest.raises(RuntimeError):
        motion.generate(runtime, request(), on_revision=revisions.append)
    revision = revisions[0]["revision"]
    (runtime / ".assets/person" / revision / file).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="output changed"):
        motion.resume(runtime, "person", revision)


@pytest.mark.parametrize("background", [False, True])
def test_cli_jobs_and_mcp_use_the_same_model(tmp_path, monkeypatch, capsys, background):
    from asset_auto.mcp_server import build_server

    server = build_server(tmp_path)
    spec = tmp_path / "motion.json"
    write_json(spec, request().model_dump())
    calls = []

    def generate(root, payload, *, on_revision=None):
        calls.append(payload)
        if on_revision:
            on_revision({"asset_id": "person", "revision": "r-new", "operation": "resume-motion"})
        return {"asset_id": "person", "revision": "r-new"}

    monkeypatch.setattr(motion, "generate", generate)
    monkeypatch.setattr(jobs.subprocess, "Popen", lambda *args, **kwargs: SimpleNamespace(pid=123))
    monkeypatch.setattr(sys, "argv", ["assetctl", "--root", str(tmp_path), "motion", str(spec),
                                     *(["--async"] if background else [])])
    assert cli.main() == 0
    result = json.loads(capsys.readouterr().out)
    if background:
        job = jobs.run(tmp_path, result["job_id"])
        assert job["recovery"]["operation"] == "resume-motion"
        result = job["result"]
    assert result["revision"] == "r-new" and calls == [request()]
    submissions = []
    monkeypatch.setattr(jobs, "submit", lambda root, op, body: submissions.append((op, body)) or {"job_id": "j"})
    asyncio.run(server.call_tool("apply_motion", {"request": request().model_dump()}))
    assert submissions == [("motion", request().model_dump())]


def test_skeleton_file_is_complete_and_ordered():
    skeleton = read_json(motion.SKELETON)
    assert len(motion.SOMA_JOINTS) == len(skeleton["parents"]) == len(skeleton["neutral_joints"]) == 77
    assert skeleton["joint_names"][0] == "Hips" and skeleton["parents"][0] == -1
    assert all(parent < index for index, parent in enumerate(skeleton["parents"]))  # Parents first, as the transfer needs.
    assert motion.REQUIRED_JOINTS <= motion.SOMA_JOINTS


def test_transition_is_submitted_like_any_other_motion(runtime, bridge):
    wanted = request(video=None, transition={"from_job": JOB, "to_job": "f" * 32, "engine": "kimodo", "end_frame": 40, "seconds": 0.8})
    assert motion.plan(runtime, wanted)["task"] == "transition"
    assert motion.task(wanted) == ["transition", JOB, "f" * 32, "--engine", "kimodo", "--end-frame", "40", "--seconds", "0.8"]
    motion.fetch_motion(runtime, wanted, runtime, "binding")
    assert [call[0] for call in bridge.submissions()] == ["transition"]
    assert read_json(runtime / comfy_bridge.CHECKPOINT)["request_id"] in bridge.submissions()[0]
    with pytest.raises(ValueError, match="only to engine kimodo"):
        request(video=None, transition={"from_job": JOB, "to_job": "f" * 32, "engine": "motionbricks", "prompt": "turn"})


def test_optional_joints_must_follow_the_rig_too(runtime):
    path = runtime / ".assets/person/r-original/manifest.json"
    manifest = read_json(path)
    bones = manifest["inspection"]["rigging"]["armatures"][0]["bones"]
    bones += [{"name": "low", "parent": "Hips"}, {"name": "high", "parent": "low"}]
    next(bone for bone in bones if bone["name"] == "Chest")["parent"] = "high"
    write_json(path, manifest)
    names = {name: name for name in motion.REQUIRED_JOINTS}
    assert motion.plan(runtime, request(bone_map=names | {"Spine1": "low", "Spine2": "high"}))["unmapped_target_bones"] == []
    with pytest.raises(ValueError, match="Spine1/Spine2 order"):
        motion.plan(runtime, request(bone_map=names | {"Spine1": "high", "Spine2": "low"}))


def test_only_the_named_job_with_motion_data_is_used(runtime, bridge, monkeypatch):
    wanted = request(video=None, job_id=JOB)
    write_json(runtime / comfy_bridge.CHECKPOINT, {"task": None, "request_id": "e" * 32, "state": "accepted"})
    bridge.tasks["e" * 32] = "kimodo"
    with pytest.raises(ValueError, match="not the one this request names"):
        motion.fetch_motion(runtime, wanted, runtime, "binding")
    (runtime / comfy_bridge.CHECKPOINT).unlink()
    real = comfy_bridge.run_task

    def without_motion(*args, **kwargs):
        record, folder, receipt = real(*args, **kwargs)
        return record, folder, receipt | {"files": [item for item in receipt["files"] if item["filename"] != "motion.npz"]}

    monkeypatch.setattr(comfy_bridge, "run_task", without_motion)
    with pytest.raises(ValueError, match="returned no motion.npz"):
        motion.fetch_motion(runtime, wanted, runtime, "binding")
    assert not (runtime / "motion-inference.json").exists()


def test_files_that_already_arrived_are_reused_without_the_gateway(runtime, bridge):
    motion.fetch_motion(runtime, request(video=None, job_id=JOB), runtime, "binding")
    asked = len(bridge.calls)
    record = read_json(runtime / comfy_bridge.CHECKPOINT)
    folder, receipt = comfy_bridge.collect(runtime, runtime, runtime / comfy_bridge.CHECKPOINT, record)
    assert receipt["id"] == JOB and len(bridge.calls) == asked
    (folder / "motion.npz").write_bytes(b"damaged")
    comfy_bridge.collect(runtime, runtime, runtime / comfy_bridge.CHECKPOINT, record)
    assert len(bridge.calls) == asked + 1
