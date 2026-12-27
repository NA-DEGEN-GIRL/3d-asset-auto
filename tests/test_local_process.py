"""Local-default processing contracts; no remote service, Blender or learned model runs."""

import hashlib
import json
import socket
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from asset_auto import cli, comfy_bridge, jobs, local_process, pipeline, tripo, tripo_process
from asset_auto.models import AssetSpec, PostprocessRequest
from asset_auto.store import Store, read_json, write_json

MOCK_BONE_MAP = {"left_foot": "Foot.L", "right_foot": "Foot.R"}


@pytest.fixture(autouse=True)
def no_remote_calls(monkeypatch):
    # Key presence must never select the paid provider, even in a configured installation.
    monkeypatch.setenv("TRIPO_API_KEY", "test-key-must-never-be-read")
    monkeypatch.delenv("TRIPO_API_KEY_FILE", raising=False)

    def denied(*args, **kwargs):
        raise AssertionError("Local processing must not construct a Tripo client or access the network")

    monkeypatch.setattr(tripo, "api_key", denied)
    monkeypatch.setattr(tripo, "TripoClient", denied)
    monkeypatch.setattr(tripo_process, "TripoClient", denied)
    monkeypatch.setattr(socket, "create_connection", denied)


def request_payload(operation="rig", **changes):
    payload = {"asset_id": "local-character", "revision": "r-source", "operation": operation}
    if operation == "segment":
        payload.update(segmentation_context=".work/parts/context.json", segmentation_parts=[
            {"name": "lid", "positive_points": [[32, 20]], "negative_points": [[32, 60]]},
        ])
    return payload | changes


@pytest.fixture
def local_source(tmp_path):
    directory = tmp_path / ".assets/local-character/r-source"
    directory.mkdir(parents=True)
    raw = glb({"asset": {"version": "2.0"}})
    (directory / "asset.glb").write_bytes(raw)
    (directory / "source.blend").write_bytes(b"original-local-source")
    manifest = {
        "asset_id": "local-character", "revision": "r-source", "created_at": "2026-09-13T00:00:00Z",
        "provider": "trellis", "spec": AssetSpec(asset_id="local-character", provider="trellis", image="reference.png").model_dump(),
        "files": {"asset.glb": {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
                  "source.blend": {"sha256": hashlib.sha256(b"original-local-source").hexdigest(), "bytes": 21}},
        "inspection": {"triangle_budget": 12000, "dimensions": [1, 1, 2], "parts": [{"name": "body"}]},
    }
    write_json(directory / "manifest.json", manifest)
    return directory, manifest


def glb(document):
    data = json.dumps(document).encode()
    data += b" " * (-len(data) % 4)
    return struct.pack("<4sII", b"glTF", 2, 20 + len(data)) + struct.pack("<I4s", len(data), b"JSON") + data


RIGGED = glb({"asset": {"version": "2.0"}, "extras": "a rigged file from the mock bridge"})
PARTS = glb({"asset": {"version": "2.0"}, "extras": "parts from the mock bridge"})


class MockBridge:
    """Stands in for the installed CLI; every task succeeds unless told otherwise."""

    def __init__(self, *, submit_code=0, fetch="ok"):
        self.calls, self.submit_code, self.fetch, self.tasks = [], submit_code, fetch, {}

    def __call__(self, root, arguments, *, timeout):
        self.calls.append([str(value) for value in arguments])
        if arguments[0] == "version":
            return {"ok": True, "data": {"version": "9.9.9", "revision": "mock"}}, 0
        if arguments[0] != "fetch":
            request_id = arguments[arguments.index("--request-id") + 1]
            self.tasks[request_id] = (arguments[0], list(arguments))
            if self.submit_code:
                return None, self.submit_code
            return {"ok": True, "data": {"id": request_id}}, 0
        if self.fetch != "ok":
            return {"ok": False, "error": {"code": self.fetch, "message": "x"}}, 4
        task, given = self.tasks[arguments[1]]
        folder = Path(arguments[arguments.index("--out") + 1]) / arguments[1]
        folder.mkdir(parents=True, exist_ok=True)
        info = {"engine": "mock-" + task, "warnings": []}
        if task == "rig":
            files = {"rigged.glb": RIGGED}
        elif task == "views":
            files = {f"color_{view:04d}.png": b"picture %d" % view for view in range(12)}
        else:
            files = {"generated.glb": PARTS, "part-001.glb": b"one"}
            info.update(parts={"part_01": {"filename": "part-001.glb", "faces": 7}},
                        unclassified=3 if "--parts" in given else 0)
        for name, data in files.items():
            (folder / name).write_bytes(data)
        listing = [{"filename": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                   for name, data in files.items()]
        write_json(folder / "receipt.json", {"id": arguments[1], "task": task, "status": "completed", "started": 1.0,
                                             "finished": 3.5, "worker": {"name": "PRIVATE-GPU-NAME"}, "files": listing, "info": info})
        return {"ok": True, "data": {"id": arguments[1], "folder": str(folder)}}, 0

    def submissions(self):
        return [call for call in self.calls if call[0] not in ("version", "fetch")]


@pytest.fixture
def bridge(monkeypatch):
    mock = MockBridge()
    monkeypatch.setattr(comfy_bridge, "cli", lambda root: "comfy-bridge")
    monkeypatch.setattr(comfy_bridge, "run_cli", mock)
    monkeypatch.setattr(pipeline, "executable", lambda *args: "test-blender")
    return mock


def prepared_request(tmp_path, local_source, operation):
    """For "segment" this needs the bridge fixture, which renders the pictures."""
    payload = request_payload(operation)
    if operation == "segment":
        context = pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
        payload["segmentation_context"] = context["context"]
    if operation == "animate":
        directory, manifest = local_source
        manifest["inspection"]["rigging"] = {"armatures": [{"name": "ImportedRig", "bones": 32}]}
        write_json(directory / "manifest.json", manifest)
    return PostprocessRequest.model_validate(payload)


def mock_presets(monkeypatch, calls):
    from asset_auto import local_motion

    def generate(root, request, out, source):
        calls.append(request.operation)
        (out / "generated.glb").write_bytes(source.read_bytes())
        result = {"provider": "local", "backend": "mock-presets", "generated_file": "generated.glb",
                  "bone_map": MOCK_BONE_MAP, "authored_frames": 25, "ground_checks": {
                      "scope": "generated.glb mock stage", "samples": 49,
                      "below_floor_samples": 0, "maximum_penetration_m": 0}}
        write_json(out / "local-motion.json", result)
        return result

    monkeypatch.setattr(local_motion, "generate", generate)


@pytest.mark.parametrize("operation", ["rig", "animate", "segment"])
def test_all_generic_postprocessing_defaults_to_local_even_when_key_exists(operation):
    request = PostprocessRequest.model_validate(request_payload(operation))
    assert request.provider == "local"
    assert jobs.processing_request(request_payload(operation)).provider == "local"


@pytest.mark.parametrize("missing", ["segmentation_context", "segmentation_parts"])
def test_named_parts_need_pictures_and_points_and_neither_means_split_by_shape(missing):
    payload = request_payload("segment")
    payload.pop(missing)
    with pytest.raises(ValidationError, match="prepare-segment"):
        PostprocessRequest.model_validate(payload)
    payload = {key: value for key, value in payload.items() if not key.startswith("segmentation_")}
    assert local_process.backend(PostprocessRequest.model_validate(payload)) == "cpu_shape"


@pytest.mark.parametrize("changes", [
    {"segmentation_view": 12}, {"segmentation_view": -1},
    {"segmentation_parts": [{"name": "lid", "positive_points": []}]},
    {"segmentation_parts": [{"name": "lid", "positive_points": [[-1, 10]]}]},
    {"segmentation_parts": [{"name": "lid", "positive_points": [[1, 10]], "negative_points": [[1, -1]]}]},
    {"segmentation_parts": [{"name": "lid", "positive_points": [[1, 10]]},
                            {"name": "lid", "positive_points": [[20, 10]]}]},
])
def test_local_segmentation_rejects_invalid_prompt_coordinates_and_duplicate_names(changes):
    with pytest.raises(ValidationError):
        PostprocessRequest.model_validate(request_payload("segment", **changes))


@pytest.mark.parametrize("field", ["positive_points", "negative_points"])
@pytest.mark.parametrize("coordinate", [1023, 1024])
def test_segmentation_prompt_pixel_coordinates_stay_within_pinned_view(field, coordinate):
    part = {"name": "lid", "positive_points": [[32, 20]], field: [[coordinate, coordinate]]}
    payload = request_payload("segment", segmentation_parts=[part])
    if coordinate == 1024:
        with pytest.raises(ValidationError, match="1024|pixel|coordinate"):
            PostprocessRequest.model_validate(payload)
    else:
        request = PostprocessRequest.model_validate(payload)
        assert getattr(request.segmentation_parts[0], field) == [(1023, 1023)]


@pytest.mark.parametrize("bone_map", [{}, {"hips": ""}, {"": "hips"}, {"hip": "pelvis", "spine": "pelvis"}])
def test_local_animation_bone_map_requires_distinct_actual_bone_names(bone_map):
    with pytest.raises(ValidationError, match="bone|motion role"):
        PostprocessRequest.model_validate(request_payload("animate", bone_map=bone_map))


def test_only_explicit_tripo_alias_selects_paid_provider():
    payload = request_payload()
    assert PostprocessRequest.model_validate(payload).provider == "local"
    assert PostprocessRequest.for_tripo(payload).provider == "tripo"
    assert jobs.processing_request(payload, tripo_only=True).provider == "tripo"
    with pytest.raises(ValueError, match="Tripo-specific"):
        PostprocessRequest.for_tripo(payload | {"provider": "local"})
    with pytest.raises(ValueError, match="Tripo-specific"):
        jobs.processing_request(payload | {"provider": "local"}, tripo_only=True)


@pytest.mark.parametrize("payload", [
    request_payload("segment", provider="tripo"),
    request_payload("animate", provider="tripo", bone_map={"hips": "pelvis"}),
])
def test_local_prompts_and_bone_mapping_cannot_be_sent_to_tripo(payload):
    with pytest.raises(ValidationError, match="cannot be sent"):
        PostprocessRequest.model_validate(payload)


@pytest.mark.parametrize("background", [False, True])
@pytest.mark.parametrize("operation", ["rig", "animate", "segment"])
def test_generic_cli_dispatches_default_local_request(tmp_path, monkeypatch, capsys, background, operation):
    path = tmp_path / "request.json"
    write_json(path, request_payload(operation))
    calls = []

    def process(root, request):
        calls.append(("direct", request.provider, request.operation))
        return {"state": "test-dispatch-only"}

    def submit(root, name, payload):
        calls.append((name, payload["provider"], payload["operation"]))
        return {"state": "test-dispatch-only"}

    monkeypatch.setattr(cli, "postprocess", process)
    monkeypatch.setattr(jobs, "submit", submit)
    arguments = ["assetctl", "--root", str(tmp_path), "process", str(path)]
    monkeypatch.setattr(sys, "argv", arguments + (["--async"] if background else []))
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["state"] == "test-dispatch-only"
    assert calls == [("process" if background else "direct", "local", operation)]


def test_async_job_submission_persists_local_provider_before_worker_start(tmp_path, monkeypatch):
    launches = []

    def launch(command, **kwargs):
        launches.append(command)
        return SimpleNamespace(pid=12345)

    monkeypatch.setattr(jobs.subprocess, "Popen", launch)
    result = jobs.submit(tmp_path, "process", request_payload())
    saved = read_json(tmp_path / ".assets/jobs" / result["job_id"] / "job.json")
    assert saved["operation"] == "process"
    assert saved["payload"]["provider"] == "local"
    assert len(launches) == 1


def test_generic_worker_calls_local_pipeline_once_and_keeps_failure_recovery(tmp_path, monkeypatch):
    directory = tmp_path / ".assets/jobs/local-job"
    write_json(directory / "job.json", {
        "job_id": "local-job", "operation": "process", "state": "queued", "payload": request_payload(),
    })
    calls = []

    def process(root, request, *, on_revision):
        calls.append(request.provider)
        on_revision({"asset_id": request.asset_id, "revision": "r-incomplete", "operation": "resume-process"})
        raise RuntimeError("local runtime unavailable in this offline dispatch test")

    monkeypatch.setattr(jobs, "postprocess", process)
    result = jobs.run(tmp_path, "local-job")
    assert result["state"] == "failed"
    assert result["recovery"]["operation"] == "resume-process"
    assert result["recovery"]["revision"] == "r-incomplete"
    assert calls == ["local"]
    assert "result" not in result


def test_paid_resume_alias_rejects_a_saved_local_job(tmp_path):
    directory = tmp_path / ".assets/local-character/r-pending"
    write_json(directory / "processing.json", {"request": PostprocessRequest.model_validate(request_payload()).model_dump()})
    payload = {"asset_id": "local-character", "revision": "r-pending"}
    assert jobs.validate_processing_resume(tmp_path, payload).provider == "local"
    with pytest.raises(ValueError, match="Tripo-specific"):
        jobs.validate_processing_resume(tmp_path, payload, tripo_only=True)


def test_modified_local_source_is_rejected_without_allocating_a_revision(tmp_path, local_source, monkeypatch):
    directory, _ = local_source
    raw = (directory / "asset.glb").read_bytes().replace(b"2.0", b"2.1")
    (directory / "asset.glb").write_bytes(raw)

    def denied(*args, **kwargs):
        raise AssertionError("A changed source must be rejected before allocating a new revision")

    monkeypatch.setattr(Store, "new_revision", denied)
    with pytest.raises(ValueError, match="Source GLB changed"):
        pipeline.postprocess(tmp_path, PostprocessRequest.model_validate(request_payload()))


@pytest.mark.parametrize("operation", ["rig", "animate", "segment"])
def test_generic_pipeline_plan_is_local_and_read_only_without_credentials(tmp_path, local_source, bridge, monkeypatch, operation):
    from asset_auto import settings

    request = prepared_request(tmp_path, local_source, operation)
    monkeypatch.setattr(settings, "executable", lambda *args: "test-blender")
    before, submitted = set(tmp_path.rglob("*")), len(bridge.submissions())
    result = pipeline.postprocess_plan(tmp_path, request)
    assert len(bridge.submissions()) == submitted
    assert result["provider"] == "local"
    assert result["estimated_credits"] == 0
    assert result["paid"] is False
    assert ("sends_input_to" in result) is (operation != "animate")
    assert result["source_sha256"] == local_source[1]["files"]["asset.glb"]["sha256"]
    assert set(tmp_path.rglob("*")) == before


def test_local_animation_accepts_an_imported_rig_without_tripo_provenance(tmp_path, local_source):
    request = prepared_request(tmp_path, local_source, "animate")
    raw, manifest, digest = pipeline.processing_source(tmp_path, request)
    assert "remote_processing" not in manifest
    assert raw == local_source[0] / "asset.glb"
    assert digest == hashlib.sha256(raw.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="completed Tripo rig"):
        pipeline.processing_source(tmp_path, request.model_copy(update={"provider": "tripo"}))


def test_local_animation_rejects_static_source_before_any_model_runs(tmp_path, local_source):
    with pytest.raises(ValueError, match="completed rigged revision"):
        pipeline.processing_source(tmp_path, PostprocessRequest.model_validate(request_payload("animate")))


@pytest.mark.parametrize("operation", ["rig", "animate", "segment"])
def test_local_pipeline_keeps_parent_and_records_local_provenance(tmp_path, local_source, bridge, monkeypatch, operation):
    request = prepared_request(tmp_path, local_source, operation)
    directory, parent = local_source
    original = {path.name: path.read_bytes() for path in directory.iterdir()}
    preset_calls, worker_calls, prepared = [], [], len(bridge.submissions())
    mock_presets(monkeypatch, preset_calls)

    def worker(root, worker_request, out):
        worker_calls.append(worker_request)
        assert worker_request["target_height"] is None
        assert worker_request["character"] is (operation != "segment")
        exported = original["asset.glb"]
        if operation == "animate":
            assert worker_request["dense_motion_check"] == {"bone_map": MOCK_BONE_MAP, "authored_frames": 25}
            document = json.loads(exported[20:])
            document["extras"] = {"test_export_stage": "final-delivery"}
            encoded = json.dumps(document).encode()
            encoded += b" " * (-len(encoded) % 4)
            exported = (struct.pack("<4sII", b"glTF", 2, 20 + len(encoded))
                        + struct.pack("<I4s", len(encoded), b"JSON") + encoded)
        (out / "asset.glb").write_bytes(exported)
        (out / "source.blend").write_bytes(b"mock-worker-export")
        report = {
            "passed": True, "errors": [], "warnings": [], "triangle_budget": 12000, "dimensions": [1, 1, 2],
            "parts": [{"name": "body"}, {"name": "lid"}] if operation == "segment" else [{"name": "body"}],
            "rigging": {"armatures": [] if operation == "segment" else [{"name": "TestRig", "bones": 32}]},
        }
        if operation == "animate":
            report["animation_quality"] = {"dense_ground_checks": {
                "scope": "final-delivery mock stage", "samples": 49, "below_floor_samples": 1,
                "maximum_penetration_m": 0.004,
                "artifact": {"file": "asset.glb", "stage": "final_delivery",
                             "sha256": hashlib.sha256(exported).hexdigest()},
            }}
        write_json(out / "inspection.json", report)

    monkeypatch.setattr(pipeline, "blender", worker)
    recovery = []
    result = pipeline.postprocess(tmp_path, request, on_revision=recovery.append)
    assert len(worker_calls) == 1
    submitted = bridge.submissions()[prepared:]
    assert [call[0] for call in submitted] == ([] if operation == "animate" else [operation])
    assert preset_calls == (["animate"] if operation == "animate" else [])
    assert result["revision"] != parent["revision"]
    assert result["parent"] == parent["revision"]
    assert result["local_processing"]["provider"] == "local"
    assert result["local_processing"]["credits_consumed"] == 0
    assert "remote_processing" not in result
    assert result["visual_review"] == "pending"
    assert recovery[0]["operation"] == "resume-process"
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == original
    if operation != "animate":
        assert result["local_processing"]["bridge"]["request_id"] in bridge.tasks
        assert "PRIVATE-GPU-NAME" not in json.dumps(result)
    if operation == "segment":
        assert result["inspection"]["segmentation"]["semantic_review"] == "pending"
        # The pictures' own job ID goes to the bridge, not the model file again.
        assert submitted[0][1] in bridge.tasks and "3 faces unclassified" in str(result["local_processing"]["warnings"])
    if operation == "animate":
        processing = result["local_processing"]
        final_checks = result["inspection"]["animation_quality"]["dense_ground_checks"]
        generated_checks = processing["generated_ground_checks"]
        assert final_checks["below_floor_samples"] == 1
        assert generated_checks["below_floor_samples"] == 0
        assert final_checks["artifact"] == {
            "file": "asset.glb", "stage": "final_delivery", "sha256": result["files"]["asset.glb"]["sha256"],
        }
        assert generated_checks["artifact"] == {
            "file": "generated.glb", "stage": "generation", "sha256": processing["generated_sha256"],
        }
        assert final_checks["artifact"]["sha256"] != generated_checks["artifact"]["sha256"]
        assert processing["ground_checks"] == final_checks
        out = directory.parent / result["revision"]
        for filename in ("local-motion.json", "local-process.json"):
            saved = read_json(out / filename)
            assert saved["ground_checks"] == final_checks
            assert saved["generated_ground_checks"] == generated_checks
    assert pipeline.resume_postprocess(tmp_path, request.asset_id, result["revision"]) == result
    assert len(worker_calls) == 1 and bridge.submissions()[prepared:] == submitted


@pytest.mark.parametrize("operation", ["rig", "animate", "segment"])
def test_cached_local_output_resumes_without_running_backend_again(tmp_path, local_source, bridge, monkeypatch, operation):
    request = prepared_request(tmp_path, local_source, operation)
    calls = []
    mock_presets(monkeypatch, calls)
    directory, manifest = local_source
    out = tmp_path / "new-revision"
    result = local_process.process(tmp_path, request, out, directory / "asset.glb", manifest)
    recovered = local_process.process(tmp_path, request, out, directory / "asset.glb", manifest, resume=True)
    assert recovered == result
    assert len(calls) == (operation == "animate")
    assert len([call for call in bridge.submissions() if call[0] == operation]) == (operation != "animate")


def test_local_animation_cannot_complete_from_generation_checks_without_final_delivery_checks(
    tmp_path, local_source, monkeypatch
):
    request = prepared_request(tmp_path, local_source, "animate")
    calls = []
    mock_presets(monkeypatch, calls)
    monkeypatch.setattr(pipeline, "executable", lambda *args: "test-blender")

    def worker_without_dense_result(root, worker_request, out):
        assert worker_request["dense_motion_check"] == {"bone_map": MOCK_BONE_MAP, "authored_frames": 25}
        (out / "asset.glb").write_bytes((local_source[0] / "asset.glb").read_bytes())
        (out / "source.blend").write_bytes(b"mock-worker-export")
        write_json(out / "inspection.json", {
            "passed": True, "errors": [], "warnings": [], "animation_quality": {},
        })

    monkeypatch.setattr(pipeline, "blender", worker_without_dense_result)
    recovery = []
    with pytest.raises(RuntimeError, match="dense_ground_checks"):
        pipeline.postprocess(tmp_path, request, on_revision=recovery.append)
    assert len(calls) == 1
    out = tmp_path / ".assets" / request.asset_id / recovery[0]["revision"]
    assert not (out / "manifest.json").exists()
    assert len(Store(tmp_path).list()) == 1


@pytest.mark.parametrize("mutation", ["source", "request", "output", "context"])
def test_local_recovery_rejects_changed_bound_input_or_output(tmp_path, local_source, bridge, mutation):
    request = prepared_request(tmp_path, local_source, "segment")
    directory, manifest = local_source
    source, out = directory / "asset.glb", tmp_path / "new-revision"
    local_process.process(tmp_path, request, out, source, manifest)
    if mutation == "source":
        source.write_bytes(source.read_bytes().replace(b"2.0", b"2.1"))
    elif mutation == "request":
        request = request.model_copy(update={"segmentation_view": 1})
    elif mutation == "context":
        context = out / "segment-context.json"  # The copy the run was started with.
        write_json(context, read_json(context) | {"changed": True})
    else:
        (out / "generated.glb").write_bytes(b"changed-output")
    with pytest.raises(ValueError, match="changed|does not match"):
        local_process.process(tmp_path, request, out, source, manifest, resume=True)
    assert [call[0] for call in bridge.submissions()] == ["views", "segment"]


def test_relative_segmentation_context_uses_runtime_root_from_another_project(tmp_path, local_source, bridge, monkeypatch):
    request = prepared_request(tmp_path, local_source, "segment")
    absolute = Path(request.segmentation_context)
    request = request.model_copy(update={"segmentation_context": absolute.relative_to(tmp_path).as_posix()})
    other_project = tmp_path / "other-project"
    other_project.mkdir()
    monkeypatch.chdir(other_project)
    assert pipeline.postprocess_plan(tmp_path, request)["context"] == str(absolute)
    directory, manifest = local_source
    processed = local_process.process(tmp_path, request, tmp_path / "new-revision", directory / "asset.glb", manifest)
    assert processed["provider"] == "local" and len(bridge.submissions()) == 2


def test_prepared_pictures_stay_outside_the_asset_and_bind_the_points(tmp_path, local_source, bridge):
    directory, _ = local_source
    original = {path.name: path.read_bytes() for path in directory.iterdir()}
    result = pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
    context = Path(result["context"])
    assert context.is_relative_to(tmp_path / ".work/segment-contexts")
    assert len(result["images"]) == 12 and all(Path(image).is_file() for image in result["images"])
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == original
    assert len(Store(tmp_path).list()) == 1
    source = directory / "asset.glb"
    assert local_process.segment_context(tmp_path, context.parent, source)[1]["views_id"] in bridge.tasks
    Path(result["images"][4]).write_bytes(b"another picture")
    with pytest.raises(ValueError, match="picture changed"):
        local_process.segment_context(tmp_path, context, source)
    source.write_bytes(source.read_bytes() + b"    ")
    with pytest.raises(ValueError, match="exact source GLB"):
        local_process.segment_context(tmp_path, context, source)


def test_prepare_segmentation_rejects_rigged_source_before_rendering(tmp_path, local_source, bridge):
    prepared_request(tmp_path, local_source, "animate")
    with pytest.raises(ValueError, match="static revision"):
        pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
    assert bridge.calls == []


def test_split_by_shape_sends_the_model_and_no_points(tmp_path, local_source, bridge):
    request = PostprocessRequest(asset_id="local-character", revision="r-source", operation="segment")
    directory, manifest = local_source
    result = local_process.process(tmp_path, request, tmp_path / "new-revision", directory / "asset.glb", manifest)
    assert result["backend"] == "cpu_shape" and result["learned_inference"] is False
    assert bridge.submissions()[0][:2] == ["segment", str(directory / "asset.glb")]
    assert "--parts" not in bridge.submissions()[0]


@pytest.mark.parametrize("objects", [1, 3])
def test_rigging_several_objects_sends_a_joined_copy_and_returns_to_the_originals(
        tmp_path, local_source, bridge, monkeypatch, objects):
    directory, manifest = local_source
    source, out, actions = directory / "asset.glb", tmp_path / "new-revision", []
    # Two objects may share one mesh, so the objects count and not the meshes.
    source.write_bytes(glb({"asset": {"version": "2.0"}, "meshes": [{}], "nodes": [{}] + [{"mesh": 0}] * objects}))

    def worker(root, folder, action, **files):
        actions.append((action, files["source"]))
        files["output"].write_bytes(b"joined copy" if action == "join" else b"original objects with weights")

    monkeypatch.setattr(local_process, "_rig_parts", worker)
    request = PostprocessRequest.model_validate(request_payload())
    result = local_process.process(tmp_path, request, out, source, manifest)
    assert local_process.mesh_objects(source) == objects
    sent = bridge.submissions()[0][1]
    if objects == 1:
        assert actions == [] and sent == str(source) and result["generated_file"] == "generated.glb"
    else:
        assert actions == [("join", source), ("restore", directory / "source.blend")]
        assert sent == str(out / "rig-input.glb")
        assert (result["generated_file"], result["rigged_as_one_mesh"]) == ("generated.blend", objects)


def test_unanswered_submission_is_continued_by_its_id_and_never_sent_twice(tmp_path, local_source, bridge):
    request = PostprocessRequest.model_validate(request_payload())
    bridge.submit_code = 4
    with pytest.raises(RuntimeError, match="resume-process queries the recorded ID") as failure:
        pipeline.postprocess(tmp_path, request)
    revision = str(failure.value).rsplit("revision=", 1)[1].rstrip(")")
    out = tmp_path / ".assets/local-character" / revision
    assert not (out / "manifest.json").exists() and len(Store(tmp_path).list()) == 1
    directory, manifest = local_source
    result = local_process.process(tmp_path, request, out, directory / "asset.glb", manifest, resume=True)
    assert (out / "generated.glb").read_bytes() == RIGGED and result["state"] == "generated"
    assert len(bridge.submissions()) == 1


def test_missing_bridge_fails_without_falling_back_to_the_paid_provider(tmp_path, local_source, bridge, monkeypatch):
    monkeypatch.setattr(comfy_bridge, "capability", lambda root: {"available": False, "reason": "comfy-bridge unavailable"})
    with pytest.raises(RuntimeError, match="comfy-bridge unavailable"):
        pipeline.postprocess(tmp_path, PostprocessRequest.model_validate(request_payload()))
    assert bridge.submissions() == [] and len(Store(tmp_path).list()) == 1


def test_step_result_cannot_replace_the_callers_integrity_bindings(tmp_path, local_source, bridge, monkeypatch):
    request = PostprocessRequest.model_validate(request_payload())
    directory, manifest = local_source
    source, out = directory / "asset.glb", tmp_path / "new-revision"
    honest = local_process.rig
    monkeypatch.setattr(local_process, "rig", lambda *args: honest(*args) | {
        "provider": "tripo", "operation": "segment", "credits_consumed": 99, "binding_sha256": "other",
        "source_sha256": "wrong-source", "generated_sha256": "wrong-output"})
    result = local_process.process(tmp_path, request, out, source, manifest)
    assert (result["provider"], result["operation"], result["credits_consumed"]) == ("local", "rig", 0)
    assert result["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert result["generated_sha256"] == hashlib.sha256(RIGGED).hexdigest()
    assert local_process.process(tmp_path, request, out, source, manifest, resume=True) == result


def test_preparing_the_same_revision_again_continues_or_reuses_its_pictures(tmp_path, local_source, bridge):
    bridge.fetch = "WAIT_TIMEOUT"
    with pytest.raises(RuntimeError, match="continue it with prepare-segment"):
        pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
    bridge.fetch = "ok"
    first = pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
    calls = len(bridge.calls)
    again = pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")
    assert again["context"] == first["context"] and again["images"] == first["images"] and len(bridge.calls) == calls
    assert len(bridge.submissions()) == 1
    Path(first["images"][0]).write_bytes(b"changed")
    assert pipeline.prepare_segmentation(tmp_path, "local-character", "r-source")["context"] != first["context"]


def test_split_by_points_resumes_after_the_pictures_are_gone(tmp_path, local_source, bridge):
    import shutil

    request = prepared_request(tmp_path, local_source, "segment")
    directory, manifest = local_source
    bridge.fetch = "WAIT_TIMEOUT"
    with pytest.raises(comfy_bridge.BridgeError):
        local_process.process(tmp_path, request, tmp_path / "child", directory / "asset.glb", manifest)
    shutil.rmtree(Path(request.segmentation_context).parent)
    bridge.fetch = "ok"
    result = local_process.process(tmp_path, request, tmp_path / "child", directory / "asset.glb", manifest, resume=True)
    assert result["state"] == "generated" and len(bridge.submissions()) == 2  # views, then one segment job


def test_a_run_started_by_the_removed_local_models_is_not_sent_to_the_gateway(tmp_path, local_source, bridge):
    request = PostprocessRequest.model_validate(request_payload())
    directory, manifest = local_source
    source, out = directory / "asset.glb", tmp_path / "old-run"
    bridge.fetch = "WAIT_TIMEOUT"
    with pytest.raises(comfy_bridge.BridgeError):
        local_process.process(tmp_path, request, out, source, manifest)
    record = read_json(out / "local-process.json")
    record.pop("inference")
    write_json(out / "local-process.json", record)
    (out / comfy_bridge.CHECKPOINT).unlink()
    calls = len(bridge.calls)
    with pytest.raises(ValueError, match="no longer has"):
        local_process.process(tmp_path, request, out, source, manifest, resume=True)
    assert len(bridge.calls) == calls


def test_joined_rigging_refuses_a_changed_editable_parent(tmp_path, local_source, bridge):
    directory, manifest = local_source
    (directory / "asset.glb").write_bytes(
        glb({"asset": {"version": "2.0"}, "meshes": [{}], "nodes": [{"mesh": 0}, {"mesh": 0}]}))
    (directory / "source.blend").write_bytes(b"edited after completion")
    with pytest.raises(ValueError, match="source.blend changed"):
        local_process.process(tmp_path, PostprocessRequest.model_validate(request_payload()), tmp_path / "child",
                              directory / "asset.glb", manifest)
    assert bridge.submissions() == []


def test_a_split_that_loses_faces_needs_repair(tmp_path, local_source, bridge, monkeypatch):
    directory, manifest = local_source
    manifest["inspection"]["triangles"] = 100
    write_json(directory / "manifest.json", manifest)

    def worker(root, request, out):
        (out / "asset.glb").write_bytes(PARTS)
        (out / "source.blend").write_bytes(b"x")
        write_json(out / "inspection.json", {"passed": True, "errors": [], "warnings": [], "triangles": 97,
                                             "parts": [{"name": "a"}, {"name": "b"}], "dimensions": [1, 1, 2],
                                             "triangle_budget": 12000})

    monkeypatch.setattr(pipeline, "blender", worker)
    result = pipeline.postprocess(tmp_path, PostprocessRequest(asset_id="local-character", revision="r-source", operation="segment"))
    assert result["state"] == "needs_repair" and "97 triangles for a model of 100" in str(result["inspection"]["errors"])
