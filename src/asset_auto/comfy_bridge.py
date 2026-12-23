"""Local generation through the installed comfy-bridge CLI.

The CLI owns transport, queueing, workflow tuning and verified downloads. This
adapter only chooses the task, keeps a recoverable checkpoint and hands the
verified GLB to the existing Blender import.
"""

import hashlib
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from .store import now, read_json, write_json

CHECKPOINT = "comfy-bridge.json"
ENGINES = ("trellis", "pixal3d")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
VIEW_ORDER = ("front", "left", "back", "right")
# Bounds of the bridge's --faces option. A budget outside them is requested at the
# nearest bound; Blender reduces the rest of the way below the minimum.
FACES_RANGE = (1000, 300000)
# A job may exist under the recorded ID even though this call posted nothing.
QUERY_ID_ERRORS = {"JOB_EXISTS", "SUBMISSION_UNKNOWN"}
GPU_WAIT_SECONDS = 600
FETCH_TIMEOUT_SECONDS = 3600


class BridgeError(RuntimeError):
    pass


def cli(root):
    from .settings import config

    explicit = os.environ.get("ASSET_AUTO_COMFY_BRIDGE") or config(root).get("comfy_bridge")
    if explicit:
        path = Path(explicit).expanduser()
        path = path if path.is_absolute() else root / path
        if path.is_file():
            return str(path.resolve())
        raise FileNotFoundError(f"Configured comfy-bridge does not exist: {path}")
    found = shutil.which("comfy-bridge")
    if found:
        return found
    raise FileNotFoundError(
        "comfy-bridge unavailable. Install and configure it for provider: local, "
        "or select provider: trellis for the direct trellis.cpp runtime"
    )


def run_cli(root, arguments, *, timeout):
    """Return (reply, exit code). A missing or unreadable reply is reported as None, never as a rejection."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        done = subprocess.run([cli(root), *arguments], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, creationflags=flags, check=False)
    except subprocess.TimeoutExpired:
        return None, None
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        return None, done.returncode
    return (reply if isinstance(reply, dict) else None), done.returncode


def capability(root):
    """Offline description; gateway reachability is deliberately not checked here."""
    try:
        path = cli(root)
    except FileNotFoundError as error:
        return {"available": False, "reason": str(error)}
    reply, code = run_cli(root, ["version"], timeout=30)
    if code != 0 or not reply or not reply.get("ok"):
        return {"available": False, "path": path, "reason": "comfy-bridge version did not return a valid reply"}
    return {"available": True, "path": path, "version": reply["data"].get("version"),
            "revision": reply["data"].get("revision"), "engines": list(ENGINES), "gateway_checked": False,
            "gateway_check": "comfy-bridge doctor --json"}


def options(spec):
    """Only what the request states. Defaults and the meaning of a preset belong to the bridge."""
    chosen = {}
    if spec.detail is not None:
        chosen["quality"] = spec.detail
    if spec.triangle_budget is not None:
        low, high = FACES_RANGE
        chosen["faces"] = min(max(spec.triangle_budget, low), high)
    for name in ("resolution", "atlas", "fov"):
        if getattr(spec, name) is not None:
            chosen[name] = getattr(spec, name)
    return chosen | {"seed": spec.seed}


def delivery_budget(spec, record):
    """Triangle ceiling for the Blender import.

    An explicit budget is strict. A preset is met by the bridge, so a small overshoot is
    accepted instead of being collapsed again across finished UV seams.
    """
    if spec.triangle_budget is not None:
        return spec.triangle_budget
    known = [(record.get("face_budget") or {}).get("target"), (record.get("source_mesh") or {}).get("triangles")]
    known = [value for value in known if isinstance(value, int) and value > 0]
    if not known:
        raise BridgeError("comfy-bridge reported no triangle target or count; set triangle_budget explicitly")
    return max(known)


def inputs(root, spec):
    """Reference images by direction. A single image is the front view."""
    from .pipeline import input_path

    given = spec.views or {"front": spec.image}
    paths = {view: input_path(root, given[view], IMAGE_SUFFIXES) for view in VIEW_ORDER if view in given}
    # The bridge compares paths, which no longer match once each reference is copied into the revision.
    if len({_sha256(path) for path in paths.values()}) != len(paths):
        raise ValueError("Each view needs its own image; omit a direction that has none")
    return paths


def task_arguments(spec, references):
    chosen = options(spec)
    others = [view for view in VIEW_ORDER[1:] if view in references]
    if others or spec.engine == "pixal3d":
        # The engine is always named: the task's own default changed between bridge versions.
        arguments = ["multiview", str(references["front"]), "--engine", spec.engine]
        for view in others:
            arguments += [f"--{view}", str(references[view])]
    else:
        arguments = ["trellis", str(references["front"])]
    for name in ("quality", "faces", "resolution", "atlas", "fov", "seed"):
        if name in chosen:
            arguments += [f"--{name}", str(chosen[name])]
    return arguments, chosen


def plan(root, spec):
    if spec.provider != "local":
        raise ValueError("Local generation plan requires provider: local")
    sources = inputs(root, spec)
    arguments, chosen = task_arguments(spec, sources)
    return {"provider": "local", "backend": "comfy-bridge", "engine": spec.engine, "task": arguments[0],
            "detail": spec.detail or "comfy-bridge default", "triangle_budget": spec.triangle_budget or "resolved by comfy-bridge",
            "requested_options": chosen,
            "unset_options": "comfy-bridge defaults", "inputs": {view: str(path) for view, path in sources.items()},
            "client": capability(root),
            "paid": False, "sends_input_to": "the operator's own Comfy3D gateway"}


def _sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _failure(reply):
    error = (reply or {}).get("error") or {}
    return error.get("code") or "NO_REPLY", error.get("message") or "comfy-bridge returned no readable reply"


def _never_posted(reply, code):
    """True only when the bridge vouches for it; an absent flag can mean a lost answer."""
    if not reply or _failure(reply)[0] in QUERY_ID_ERRORS:
        return False
    submitted = (reply.get("data") or {}).get("submitted")
    # Exit 2 is a usage/input rejection; the parser raises it before a task exists, so it carries no flag.
    return submitted is False or (submitted is None and code == 2)


def generate(root, spec, out, *, resume=False):
    from .pipeline import validate_glb

    checkpoint = out / CHECKPOINT
    raw = out / "generated.glb"
    if resume:
        if not checkpoint.is_file():
            raise BridgeError("No recorded comfy-bridge request; submit a new generate request")
        record = read_json(checkpoint)
    else:
        if checkpoint.exists():
            raise BridgeError("comfy-bridge request already recorded; resume it instead of submitting again")
        references = {}
        for view, source in inputs(root, spec).items():
            references[view] = out / ((f"reference-{view}" if spec.views else "reference") + source.suffix.lower())
            shutil.copy2(source, references[view])
        arguments, chosen = task_arguments(spec, references)
        client = capability(root)
        if not client["available"]:
            raise BridgeError(client["reason"])
        record = {
            "backend": "comfy-bridge", "client": {key: client.get(key) for key in ("version", "revision")},
            "engine": spec.engine, "task": arguments[0], "detail": spec.detail, "requested_options": chosen,
            "request_id": uuid.uuid4().hex, "views": list(references),
            "references": [{"view": view, "file": path.name, "sha256": _sha256(path)} for view, path in references.items()],
            "state": "submitting", "started_at": now(),
        }
        # The ID is durable before the gateway can accept it; a crash from here on is an unknown outcome.
        write_json(checkpoint, record)
        reply, code = run_cli(
            root, [*arguments, "--submit-only", "--request-id", record["request_id"],
                   "--gpu-wait", str(GPU_WAIT_SECONDS)], timeout=GPU_WAIT_SECONDS + 600)
        if code == 0 and reply and reply.get("ok") and (reply.get("data") or {}).get("id") == record["request_id"]:
            record.update(state="accepted", updated_at=now())
        elif _never_posted(reply, code):
            record.update(state="not_submitted", error=dict(zip(("code", "message"), _failure(reply))), updated_at=now())
        else:
            record.update(state="submission_unknown", error=dict(zip(("code", "message"), _failure(reply))),
                          updated_at=now())
        write_json(checkpoint, record)
        if record["state"] == "not_submitted":
            raise BridgeError(f"comfy-bridge rejected the request before submission: {record['error']['message']}")
        if record["state"] == "submission_unknown":
            raise BridgeError(
                "comfy-bridge submission outcome is unknown; resume-generate queries the recorded ID "
                f"and never submits again ({record['error']['code']})")
    if record.get("state") == "not_submitted":
        raise BridgeError("This request was rejected before submission; submit a new generate request")
    if record.get("generated_sha256") and raw.is_file() and _sha256(raw) == record["generated_sha256"]:
        return record
    reply, code = run_cli(
        root, ["fetch", record["request_id"], "--out", str(out / "bridge"),
               "--timeout", str(FETCH_TIMEOUT_SECONDS)], timeout=FETCH_TIMEOUT_SECONDS + 900)
    if code != 0 or not reply or not reply.get("ok"):
        name, message = _failure(reply)
        state = {"JOB_FAILED": "failed", "JOB_NOT_FOUND": "not_found"}.get(name, "waiting")
        record.update(state=state, error={"code": name, "message": message}, updated_at=now())
        write_json(checkpoint, record)
        if state == "failed":
            raise BridgeError(f"comfy-bridge job failed: {message}")
        if state == "not_found":
            raise BridgeError("The gateway has no job with the recorded ID. Check the gateway with comfy-bridge "
                              "doctor; if absence is confirmed, submit a new generate request")
        raise BridgeError(f"comfy-bridge result is not ready ({name}); use resume-generate with the same revision")
    data = reply["data"]
    folder = Path(data["folder"]).resolve()
    if (out / "bridge").resolve() not in folder.parents:
        raise BridgeError("comfy-bridge reported a result folder outside this revision")
    receipt = read_json(folder / "receipt.json")
    if receipt.get("id") != record["request_id"] or receipt.get("task") != record["task"] \
            or receipt.get("status") != "completed":
        raise BridgeError("comfy-bridge receipt does not match the recorded request")
    listed = {entry["filename"]: entry for entry in receipt.get("files", [])}
    model = folder / "model.glb"
    if "model.glb" not in listed or not model.is_file() or _sha256(model) != listed["model.glb"]["sha256"]:
        raise BridgeError("comfy-bridge result has no verified model.glb")
    validate_glb(model)
    shutil.copy2(model, raw)
    info = receipt.get("info") or {}
    mesh, texture = info.get("mesh") or {}, info.get("texture") or {}
    record.update(
        state="fetched", updated_at=now(), generated_sha256=_sha256(raw),
        result_folder=str(folder.relative_to(out.resolve())).replace("\\", "/"),
        # Worker and device details stay in the private receipt beside the result.
        applied={"engine": info.get("engine"), "options": info.get("options") or data.get("options"),
                 "surface_processing": info.get("surface_processing"), "cleanup": (mesh.get("cleanup") or {}).get("policy")},
        face_budget=info.get("face_budget"),
        # An automatic texture pass can fall back to the engine's own material.
        texture={key: texture.get(key) for key in ("applied", "fallback_reason") if texture.get(key)} or None,
        # Identifies the worker implementation while its workflows keep changing.
        workflow_version=info.get("workflow_version"), warnings=info.get("warnings") or [],
        seconds=round(receipt["finished"] - receipt["started"], 1)
        if isinstance(receipt.get("finished"), (int, float)) and isinstance(receipt.get("started"), (int, float)) else None,
        source_mesh={key: mesh.get(key) for key in ("triangles", "vertices", "texture_sizes") if key in mesh}
        | {"flagged_edges": (mesh.get("surface_review") or {}).get("flagged_edges")},
    )
    record.pop("error", None)
    write_json(checkpoint, record)
    return record


def provenance(record):
    return {key: record[key] for key in (
        "backend", "client", "engine", "task", "views", "detail", "requested_options", "request_id", "applied",
        "face_budget", "texture", "workflow_version", "warnings", "seconds", "source_mesh",
    ) if key in record}
