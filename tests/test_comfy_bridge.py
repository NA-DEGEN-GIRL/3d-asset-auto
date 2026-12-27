"""Local generation through comfy-bridge: routing, checkpoints and recovery, with a mock CLI and no gateway."""

import hashlib
import struct
from pathlib import Path

import pytest
from pydantic import ValidationError

from asset_auto import comfy_bridge, jobs, pipeline
from asset_auto.models import DETAIL_TRIANGLE_BUDGETS, AssetSpec, EditRequest
from asset_auto.store import Store, read_json, write_json

SCENE = b'{"asset":{"version":"2.0"}}  '
GLB = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(SCENE), len(SCENE), b"JSON") + SCENE


class MockBridge:
    """Stands in for the installed CLI; records every invocation."""

    def __init__(self, *, submit=("ok", 0), fetch="ok", triangles=29000, target=30000):
        self.calls, self.submit, self.fetch = [], submit, fetch
        self.triangles, self.target = triangles, target

    def __call__(self, root, arguments, *, timeout):
        self.calls.append(list(arguments))
        if arguments[0] == "version":
            return {"ok": True, "data": {"version": "9.9.9", "revision": "mock"}}, 0
        if arguments[0] in ("trellis", "multiview"):
            request_id = arguments[arguments.index("--request-id") + 1]
            kind, code, *flag = self.submit
            if kind == "ok":
                return {"ok": True, "data": {"id": request_id, "prompt_id": "p"}}, code
            if kind == "silent":
                return None, code
            data = {"id": request_id, "submitted": flag[0]} if flag else None
            return {"ok": False, "data": data, "error": {"code": kind, "message": kind.lower()}}, code
        assert arguments[0] == "fetch"
        if self.fetch != "ok":
            return {"ok": False, "data": {"id": arguments[1]}, "error": {"code": self.fetch, "message": "x"}}, 4
        folder = Path(arguments[arguments.index("--out") + 1]) / arguments[1]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "model.glb").write_bytes(GLB)
        task = self.submissions()[0][0]
        receipt = {
            "id": arguments[1], "task": task, "status": "completed", "started": 10.0, "finished": 52.5,
            "worker": {"name": "PRIVATE-GPU-NAME", "slot": "9Z"},
            "files": [{"filename": "model.glb", "sha256": hashlib.sha256(GLB).hexdigest(), "bytes": len(GLB)}],
            "info": {"engine": "mock-engine", "options": {"seed": 42},
                     "face_budget": {"target": self.target, "actual": self.triangles, "explicit": True},
                     "texture": {"applied": "native", "fallback_reason": "mock", "inference": {"device": "PRIVATE-GPU-NAME"}},
                     "workflow_version": "mock-workflow-3", "warnings": ["thin surfaces"],
                     "mesh": {"triangles": self.triangles, "vertices": 100000, "texture_sizes": [[1024, 1024]],
                              "surface_review": {"flagged_edges": 9}, "cleanup": {"policy": "conservative-v1"}}},
        }
        write_json(folder / "receipt.json", receipt)
        return {"ok": True, "data": {"id": arguments[1], "folder": str(folder), "files": receipt["files"]}}, 0

    def submissions(self):
        return [call for call in self.calls if call[0] in ("trellis", "multiview")]


def mock_blender(root, request, out):
    (out / "asset.glb").write_bytes(GLB)
    (out / "source.blend").write_bytes(b"local source")
    write_json(out / "inspection.json", {"passed": True, "triangle_budget": request["triangle_budget"]})


@pytest.fixture
def host(tmp_path, monkeypatch):
    (tmp_path / "reference.png").write_bytes(b"image fixture; no engine reads it")
    monkeypatch.setattr(pipeline, "executable", lambda *args: "blender")
    monkeypatch.setattr(pipeline, "blender", mock_blender)
    monkeypatch.setattr(comfy_bridge, "cli", lambda root: "comfy-bridge")
    return tmp_path


def use(monkeypatch, bridge):
    monkeypatch.setattr(comfy_bridge, "run_cli", bridge)
    return bridge


def test_spec_defaults_engine_detail_and_keeps_unset_generation_options():
    spec = AssetSpec(asset_id="prop", image="reference.png")
    assert (spec.provider, spec.engine, spec.detail) == ("local", "trellis", None)
    assert spec.triangle_budget is None  # the bridge resolves its preset and reports the target
    assert spec.resolution is None and spec.atlas is None
    for detail, budget in DETAIL_TRIANGLE_BUDGETS.items():
        assert AssetSpec(asset_id="prop", provider="tripo", image="r.png", detail=detail).triangle_budget == budget
    unset = AssetSpec(asset_id="prop", provider="tripo", image="r.png")
    assert unset.triangle_budget == DETAIL_TRIANGLE_BUDGETS["high"]
    assert AssetSpec(asset_id="prop", image="r.png", detail="high", triangle_budget=900).triangle_budget == 900
    # Stored specs are validated again for edits and resumes.
    assert AssetSpec.model_validate(spec.model_dump()) == spec


@pytest.mark.parametrize("fields, message", [
    ({"provider": "trellis", "engine": "pixal3d"}, "requires provider: local"),
    ({"provider": "tripo", "engine": "trellis"}, "requires provider: local"),
    ({"engine": "pixal3d", "atlas": 2048}, "pixal3d runs at resolution 1024"),
    ({"engine": "pixal3d", "resolution": 512}, "pixal3d runs at resolution 1024"),
    ({"provider": "trellis", "resolution": 1536}, "Direct trellis.cpp supports"),
    ({"fov": 35}, "fov requires engine: pixal3d"),
    ({"views": {"front": "a.png", "back": "b.png"}}, "not both"),
    ({"image": None}, "requires a reference image or named views"),
    ({"image": None, "views": {"front": "a.png"}}, "at least one other"),
    ({"image": None, "views": {"left": "a.png", "back": "b.png"}}, "requires front"),
    ({"image": None, "views": {"front": "a.png", "back": "b.png"}, "resolution": 1536}, "Multi-view trellis accepts"),
    ({"image": None, "views": {"front": "a.png", "back": "b.png"}, "atlas": 2048}, "Multi-view trellis accepts"),
    ({"image": None, "views": {"front": "a.png", "back": "b.png"}, "provider": "trellis"}, "require the local provider"),
])
def test_spec_rejects_options_the_selected_path_cannot_honour(fields, message):
    with pytest.raises(ValidationError, match=message):
        AssetSpec(**({"asset_id": "prop", "image": "reference.png"} | fields))


def test_earlier_manifest_specs_remain_valid():
    legacy = {"asset_id": "old", "provider": "trellis", "image": "r.png", "triangle_budget": 12000,
              "resolution": 1024, "atlas": 2048, "seed": 7}
    spec = AssetSpec.model_validate(legacy)
    assert (spec.engine, spec.triangle_budget, spec.resolution, spec.atlas) == (None, 12000, 1024, 2048)
    direct = AssetSpec(asset_id="old", provider="trellis", image="r.png")
    assert (direct.resolution, direct.atlas) == (512, 1024)
    imported = AssetSpec.model_validate({"asset_id": "old", "provider": "import", "source": "m.glb",
                                         "triangle_budget": 12000, "resolution": 512, "atlas": 1024})
    assert imported.engine is None


@pytest.mark.parametrize("fields, task, expected, absent", [
    ({}, "trellis", ["--seed", "42"], ["--quality", "--resolution", "--atlas", "--engine", "--faces"]),
    ({"detail": "source"}, "trellis", ["--quality", "source", "--seed", "42"], ["--resolution", "--atlas", "--faces"]),
    ({"detail": "max"}, "trellis", ["--quality", "max", "--seed", "42"], ["--resolution", "--atlas", "--faces"]),
    ({"detail": "high", "resolution": 1536, "atlas": 4096}, "trellis",
     ["--quality", "high", "--resolution", "1536", "--atlas", "4096"], ["--faces"]),
    ({"engine": "pixal3d", "detail": "low", "seed": 7}, "multiview",
     ["--engine", "pixal3d", "--quality", "low", "--seed", "7"], ["--resolution", "--atlas", "--faces"]),
    ({"detail": "max", "triangle_budget": 8000}, "trellis", ["--quality", "max", "--faces", "8000"], ["--atlas"]),
    ({"triangle_budget": 8000}, "trellis", ["--faces", "8000"], ["--quality"]),
    ({"triangle_budget": 500}, "trellis", ["--faces", "1000"], ["--quality"]),
    ({"triangle_budget": 900000}, "trellis", ["--faces", "300000"], ["--quality"]),
])
def test_only_stated_options_reach_the_bridge(fields, task, expected, absent):
    arguments, _ = comfy_bridge.task_arguments(AssetSpec(asset_id="prop", image="r.png", **fields), {"front": Path("r.png")})
    assert arguments[0] == task
    joined = " ".join(arguments)
    assert " ".join(expected) in joined
    assert not any(flag in arguments for flag in absent)


@pytest.mark.parametrize("fields, directions, expected", [
    ({}, ("back", "front"), ["--engine", "trellis", "--back", "back.png", "--seed", "42"]),
    ({"detail": "low"}, ("right", "back", "left", "front"),
     ["--engine", "trellis", "--left", "left.png", "--back", "back.png", "--right", "right.png",
      "--quality", "low", "--seed", "42"]),
    ({"engine": "pixal3d", "fov": 35}, ("front", "left"),
     ["--engine", "pixal3d", "--left", "left.png", "--fov", "35.0", "--seed", "42"]),
])
def test_named_views_use_the_multiview_task_with_an_explicit_engine(fields, directions, expected):
    spec = AssetSpec(asset_id="prop", views={view: f"{view}.png" for view in directions}, **fields)
    arguments, _ = comfy_bridge.task_arguments(spec, {view: Path(f"{view}.png") for view in directions})
    assert arguments == ["multiview", "front.png", *expected]


def test_multi_view_generation_copies_each_direction_and_records_it(host, monkeypatch):
    for view in ("front", "back"):
        (host / f"{view}.png").write_bytes(view.encode())
    bridge = use(monkeypatch, MockBridge())
    spec = AssetSpec(asset_id="prop", views={"back": "back.png", "front": "front.png"})
    assert list(comfy_bridge.plan(host, spec)["inputs"]) == ["front", "back"]
    manifest = pipeline.generate(host, spec)
    out = Store(host).revision("prop", manifest["revision"])
    submit = bridge.submissions()[0]
    assert submit[:6] == ["multiview", str(out / "reference-front.png"), "--engine", "trellis",
                          "--back", str(out / "reference-back.png")]
    assert (out / "reference-back.png").read_bytes() == b"back"
    assert manifest["local_generation"]["views"] == ["front", "back"]
    assert [entry["view"] for entry in read_json(out / comfy_bridge.CHECKPOINT)["references"]] == ["front", "back"]


def test_one_image_cannot_stand_in_for_two_directions(host, monkeypatch):
    (host / "copy.png").write_bytes((host / "reference.png").read_bytes())
    bridge = use(monkeypatch, MockBridge())
    spec = AssetSpec(asset_id="prop", views={"front": "reference.png", "back": "copy.png"})
    with pytest.raises(ValueError, match="needs its own image"):
        comfy_bridge.plan(host, spec)
    with pytest.raises(RuntimeError, match="needs its own image"):
        pipeline.generate(host, spec)
    assert not bridge.submissions()


def test_generation_records_the_request_before_submitting_and_keeps_device_names_private(host, monkeypatch):
    seen = {}

    class Recording(MockBridge):
        def __call__(self, root, arguments, *, timeout):
            if arguments[0] == "trellis":
                revision = next((host / ".assets/prop").iterdir())
                seen.update(read_json(revision / comfy_bridge.CHECKPOINT))
            return super().__call__(root, arguments, timeout=timeout)

    bridge = use(monkeypatch, Recording())
    manifest = pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))
    submit = bridge.submissions()[0]
    assert seen["state"] == "submitting" and seen["request_id"] == submit[submit.index("--request-id") + 1]
    assert "--submit-only" in submit and Path(submit[1]).parent.name == manifest["revision"]
    generation = manifest["local_generation"]
    assert generation["backend"] == "comfy-bridge" and generation["engine"] == "trellis"
    assert generation["client"] == {"version": "9.9.9", "revision": "mock"}
    assert generation["applied"]["engine"] == "mock-engine" and generation["seconds"] == 42.5
    assert generation["source_mesh"]["triangles"] == 29000
    assert generation["face_budget"]["target"] == 30000 and generation["requested_options"] == {"seed": 42}
    assert generation["texture"] == {"applied": "native", "fallback_reason": "mock"}
    assert generation["workflow_version"] == "mock-workflow-3" and generation["warnings"] == ["thin surfaces"]
    assert manifest["provider"] == "local" and manifest["inspection"]["triangle_budget"] == 30000
    assert "PRIVATE-GPU-NAME" not in str(manifest)
    out = Store(host).revision("prop", manifest["revision"])
    assert read_json(out / comfy_bridge.CHECKPOINT)["state"] == "fetched"
    assert (out / "generated.glb").read_bytes() == GLB and (out / "reference.png").is_file()


@pytest.mark.parametrize("submit", [("SUBMISSION_UNKNOWN", 4), ("CONNECTION_FAILED", 3), ("silent", None), ("silent", 0),
                                    ("GPU_BUSY", 3), ("JOB_EXISTS", 4, False), ("SUBMISSION_UNKNOWN", 2, False)])
def test_unknown_submission_is_never_replayed_and_resume_only_queries(host, monkeypatch, submit):
    bridge = use(monkeypatch, MockBridge(submit=submit))
    with pytest.raises(RuntimeError, match="outcome is unknown") as failure:
        pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))
    revision = str(failure.value).rsplit("revision=", 1)[1].rstrip(")")
    out = host / ".assets/prop" / revision
    record = read_json(out / comfy_bridge.CHECKPOINT)
    assert record["state"] == "submission_unknown" and Store(host).list() == []
    resumed = pipeline.resume_generation(host, "prop", revision)
    assert resumed["revision"] == revision
    assert len(bridge.submissions()) == 1
    assert bridge.calls[-1][:2] == ["fetch", record["request_id"]]


@pytest.mark.parametrize("fields, triangles, ceiling", [
    ({}, 29000, 30000),
    ({}, 30400, 30400),  # a preset is not collapsed again for a small overshoot
    ({"triangle_budget": 30000}, 30400, 30000),  # an explicit budget stays strict
    ({"triangle_budget": 500}, 1000, 500),
])
def test_blender_ceiling_follows_the_reported_target_unless_the_budget_is_explicit(
        host, monkeypatch, fields, triangles, ceiling):
    use(monkeypatch, MockBridge(triangles=triangles))
    manifest = pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png", **fields))
    assert manifest["inspection"]["triangle_budget"] == ceiling


def test_missing_density_report_is_refused_unless_the_budget_is_explicit():
    spec = AssetSpec(asset_id="prop", image="r.png")
    with pytest.raises(comfy_bridge.BridgeError, match="set triangle_budget explicitly"):
        comfy_bridge.delivery_budget(spec, {"face_budget": None, "source_mesh": {}})
    assert comfy_bridge.delivery_budget(spec, {"source_mesh": {"triangles": 147000}}) == 147000


def test_part_edit_of_a_detail_level_asset_uses_the_delivered_ceiling(host, monkeypatch):
    use(monkeypatch, MockBridge())
    parent = pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))
    edited = pipeline.edit_asset(host, EditRequest.model_validate(
        {"asset_id": "prop", "revision": parent["revision"], "changes": [{"part": "body", "scale": [1, 1, 2]}]}))
    assert parent["spec"]["triangle_budget"] is None and edited["inspection"]["triangle_budget"] == 30000


@pytest.mark.parametrize("submit", [("USAGE", 2), ("INVALID_INPUT", 2, False), ("NODE_INCOMPATIBLE", 3, False), ("GPU_BUSY", 3, False)])
def test_failure_before_submission_is_reported_as_such_and_cannot_be_resumed(host, monkeypatch, submit):
    bridge = use(monkeypatch, MockBridge(submit=submit))
    with pytest.raises(RuntimeError, match="rejected the request before submission") as failure:
        pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))
    revision = str(failure.value).rsplit("revision=", 1)[1].rstrip(")")
    with pytest.raises(comfy_bridge.BridgeError, match="submit a new"):
        pipeline.resume_generation(host, "prop", revision)
    assert len(bridge.submissions()) == 1 and not any(call[0] == "fetch" for call in bridge.calls)


@pytest.mark.parametrize("code, state, message", [
    ("WAIT_TIMEOUT", "waiting", "resume-generate"),
    ("JOB_FAILED", "failed", "job failed"),
    ("JOB_NOT_FOUND", "not_found", "no job with the recorded ID"),
])
def test_fetch_outcomes_keep_the_revision_incomplete_with_the_same_id(host, monkeypatch, code, state, message):
    bridge = use(monkeypatch, MockBridge(fetch=code))
    with pytest.raises(RuntimeError, match=message) as failure:
        pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))
    revision = str(failure.value).rsplit("revision=", 1)[1].rstrip(")")
    record = read_json(host / ".assets/prop" / revision / comfy_bridge.CHECKPOINT)
    assert record["state"] == state and Store(host).list() == []
    bridge.fetch = "ok"
    assert pipeline.resume_generation(host, "prop", revision)["revision"] == revision
    assert len(bridge.submissions()) == 1


def test_blender_failure_resumes_from_the_verified_download_without_contacting_the_bridge(host, monkeypatch):
    bridge = use(monkeypatch, MockBridge())

    def broken(root, request, out):
        raise RuntimeError("render interrupted")

    monkeypatch.setattr(pipeline, "blender", broken)
    with pytest.raises(RuntimeError, match="render interrupted") as failure:
        pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png", engine="pixal3d"))
    revision = str(failure.value).rsplit("revision=", 1)[1].rstrip(")")
    calls = len(bridge.calls)
    monkeypatch.setattr(pipeline, "blender", mock_blender)
    manifest = pipeline.resume_generation(host, "prop", revision)
    assert manifest["local_generation"]["engine"] == "pixal3d" and manifest["local_generation"]["task"] == "multiview"
    assert len(bridge.calls) == calls

    def denied(*args, **kwargs):
        raise AssertionError("A completed revision needs no bridge call or Blender")

    monkeypatch.setattr(comfy_bridge, "run_cli", denied)
    monkeypatch.setattr(pipeline, "blender", denied)
    assert pipeline.resume_generation(host, "prop", revision) == manifest


def test_mismatched_receipt_or_outside_folder_is_refused(host, monkeypatch):
    class Wrong(MockBridge):
        def __call__(self, root, arguments, *, timeout):
            reply, code = super().__call__(root, arguments, timeout=timeout)
            if arguments[0] == "fetch":
                folder = Path(reply["data"]["folder"])
                write_json(folder / "receipt.json", read_json(folder / "receipt.json") | {"id": "f" * 32})
            return reply, code

    use(monkeypatch, Wrong())
    with pytest.raises(RuntimeError, match="receipt does not match"):
        pipeline.generate(host, AssetSpec(asset_id="prop", image="reference.png"))

    class Outside(MockBridge):
        def __call__(self, root, arguments, *, timeout):
            reply, code = super().__call__(root, arguments, timeout=timeout)
            if arguments[0] == "fetch":
                reply["data"]["folder"] = str(host)
            return reply, code

    use(monkeypatch, Outside())
    with pytest.raises(RuntimeError, match="outside this revision"):
        pipeline.generate(host, AssetSpec(asset_id="other", image="reference.png"))


def test_job_exposes_recovery_link_and_resume_job_completes(host, monkeypatch):
    bridge = use(monkeypatch, MockBridge(fetch="WAIT_TIMEOUT"))
    spec = AssetSpec(asset_id="prop", image="reference.png")
    write_json(jobs.job_dir(host, "first") / "job.json",
               {"job_id": "first", "operation": "generate", "payload": spec.model_dump(), "state": "queued"})
    failed = jobs.run(host, "first")
    recovery = failed["recovery"]
    assert failed["state"] == "failed" and recovery["operation"] == "resume-generate"
    bridge.fetch = "ok"
    payload = {key: recovery[key] for key in ("asset_id", "revision")}
    write_json(jobs.job_dir(host, "second") / "job.json",
               {"job_id": "second", "operation": "resume-generate", "payload": payload, "state": "queued"})
    resumed = jobs.run(host, "second")
    assert resumed["state"] == "succeeded" and resumed["result"]["revision"] == recovery["revision"]
    assert len(bridge.submissions()) == 1


def test_child_revisions_inherit_local_generation(host, monkeypatch):
    use(monkeypatch, MockBridge())
    spec = AssetSpec(asset_id="prop", image="reference.png")
    parent = pipeline.generate(host, spec)
    revision, out = Store(host).new_revision("prop")
    mock_blender(host, {"triangle_budget": spec.triangle_budget}, out)
    child = pipeline.finalize(host, spec, revision, out, parent=parent["revision"])
    assert child["local_generation"] == parent["local_generation"]


def test_missing_cli_is_named_and_plan_is_offline(host, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(comfy_bridge.shutil, "which", lambda name: None)
    monkeypatch.delenv("ASSET_AUTO_COMFY_BRIDGE", raising=False)
    described = comfy_bridge.capability(host)
    assert not described["available"] and "Install and configure" in described["reason"]
    monkeypatch.setattr(comfy_bridge, "run_cli", lambda *args, **kwargs: pytest.fail("plan must not run the CLI"))
    monkeypatch.setattr(comfy_bridge, "capability", lambda root: {"available": False})
    proposed = comfy_bridge.plan(host, AssetSpec(asset_id="prop", image="reference.png", detail="high"))
    assert proposed["task"] == "trellis" and proposed["requested_options"] == {"quality": "high", "seed": 42}
    assert proposed["triangle_budget"] == "resolved by comfy-bridge" and proposed["paid"] is False
