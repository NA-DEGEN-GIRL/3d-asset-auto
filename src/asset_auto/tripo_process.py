"""Recoverable, explicitly selected Tripo processing of existing asset revisions."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from .glb_transform import rotate_scene_y
from .store import now, read_json, write_json
from .tripo import (
    EXPIRED,
    MAX_UPLOAD_MODEL_BYTES,
    PRICE_CHECKED,
    PRICE_SOURCE,
    TERMINAL_FAILURES,
    TripoClient,
    TripoError,
    TripoRejected,
    recover_task,
    validate_image,
)

if TYPE_CHECKING:
    from .models import PostprocessRequest

SEGMENT_MODEL = "v2.0-20260430"
RIG_MODEL = "v3.0-20260909"
FIRST_RIG_MODEL = "v1.0-20240301"
MAX_RIG_TRIANGLES = 100_000
RIG_TYPES = ("biped", "quadruped", "hexapod", "octopod", "avian", "serpentine", "aquatic", "others")
# Vendor preset lists, checked 2026-12-27. A v1.0 rig has more than 90; the vendor refuses unknown names unpaid.
BIPED_PRESETS = ("idle", "walk", "run", "dive", "climb", "jump", "slash", "shoot", "hurt", "fall", "turn")
CREATURE_PRESETS = {
    "quadruped": ("walk",), "hexapod": ("walk",), "octopod": ("walk",), "serpentine": ("march",), "aquatic": ("march",),
}
RIG_INPUT_YAWS = {"+z": 90, "-z": -90, "-x": 180, "+x": 0}
ORIENTATION_FIELDS = {"rig_forward_axis", "provider_forward_axis", "input_rotation_y_degrees", "output_yaw_degrees"}
STAGES = {
    "rig": [("rig-check", "/animations/rig-check", 0), ("rig", "/animations/rig", 25)],
    "animate": [("animate", "/animations/retarget", 10)],
    "segment": [("segment", "/mesh/segment", 40)],
    "smartsegment": [("smartsegment", "/mesh/smartsegment", 55)],
    "texture": [("texture", "/models/texture", 20)],
}
# Standard texture costs less than the detailed default above.
STAGE_COST_OVERRIDES = {("texture", "standard"): 10}
IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
# Options added after paid tasks already existed: excluded from request fingerprints while at their defaults.
LATER_DEFAULTS = {
    "segmentation_reference": None, "split_by_connectivity": True, "smartsegment_granularity": "medium",
    "smartsegment_hint": None,
    "texture_reference": None, "texture_text": None, "texture_model": "v3.0-20250812",
    "texture_quality": "detailed", "texture_pbr": True, "texture_delight": True,
    "segmentation_mode": "part", "segmentation_prompt": None, "rig_spec": "tripo",
}
PUBLIC_FIELDS = {
    "provider", "api_version", "operation", "model", "rig_task_id", "rig_model", "rig_type", "animation",
    "animate_in_place", "segmentation_granularity", "estimated_credits", "max_credits", "within_budget",
    "budget_scope", "price_source", "price_checked", "state", "started_at", "updated_at", "downloaded_at",
    "download_sha256", "credits_consumed", "credits_fully_reported", "reported_over_budget", "source_sha256",
    "prepared_file", "prepared_sha256", "split_by_connectivity", "segmentation_reference", "smartsegment_granularity",
    "smartsegment_hint", "smartsegment_prompt", "segmentation_mode", "segmentation_prompt", "rig_spec",
    "animation_preset", "texture_delight", "source_generation_expired",
    "texture_model", "texture_quality", "texture_pbr", "texture_text", "texture_reference", "texture_input",
    "source_generation_task_id",
} | ORIENTATION_FIELDS
PUBLIC_STAGE_FIELDS = {
    "name", "endpoint", "estimated_credits", "state", "task_id", "credits_consumed", "progress",
    "submitted_at", "updated_at", "riggable", "rig_type", "rejection_code",
}


def _orientation(axis):
    if axis not in RIG_INPUT_YAWS:
        raise TripoError("Unsupported rig forward axis")
    yaw = RIG_INPUT_YAWS[axis]
    return {
        "rig_forward_axis": axis, "provider_forward_axis": "+x",
        "input_rotation_y_degrees": yaw, "output_yaw_degrees": -yaw,
    }


def _inherited_orientation(source_manifest):
    provenance = source_manifest.get("remote_processing") or {}
    if not isinstance(provenance, dict):
        raise TripoError("Animation requires recorded Tripo rig provenance")
    if not any(field in provenance for field in ORIENTATION_FIELDS):
        # Previously processed rigs had no input rotation or compensating output rotation.
        return _orientation("+x")
    expected = _orientation(provenance.get("rig_forward_axis"))
    if any(provenance.get(field) != value for field, value in expected.items()):
        raise TripoError("Parent rig orientation metadata does not match its forward axis")
    return expected


def rig_choice(request, source_manifest=None):
    """The rig version and body type: chosen for a new rig, inherited from the parent for an animation."""
    if request.operation != "animate" or source_manifest is None:
        return request.rig_model or RIG_MODEL, request.rig_type or "biped"
    provenance = source_manifest.get("remote_processing") or {}
    if not isinstance(provenance, dict):
        raise TripoError("Animation requires recorded Tripo rig provenance")
    model, body = provenance.get("rig_model") or FIRST_RIG_MODEL, provenance.get("rig_type") or "biped"
    if model not in (RIG_MODEL, FIRST_RIG_MODEL) or body not in (RIG_TYPES if model == RIG_MODEL else ("biped",)):
        raise TripoError(f"Animation requires a compatible Tripo rig; the parent records {model} {body}")
    if request.rig_type not in (None, body):
        raise TripoError(f"The parent rig is {body}, not {request.rig_type}; animation keeps the parent's rig")
    if request.rig_model not in (None, model):
        raise TripoError(f"The parent rig was made with {model}; animation keeps the parent's rig model version")
    return model, body


def animation_preset(name, model, body):
    if model == FIRST_RIG_MODEL:
        return f"preset:biped:{name}"
    available = BIPED_PRESETS if body == "biped" else CREATURE_PRESETS.get(body, ())
    if name not in available:
        raise TripoError(f"Tripo has no {name!r} preset for a {body} rig from {model}; available: {', '.join(available) or 'none'}")
    return f"preset:{name}" if body == "biped" else f"preset:{body}:{name}"


def plan(request: PostprocessRequest, source_manifest=None):
    """Estimate the requested operation locally, without credentials or network calls."""
    if request.provider != "tripo" or request.operation not in STAGES:
        raise ValueError("Postprocessing requires an explicit supported Tripo operation")
    variant = request.texture_quality if request.operation == "texture" else None
    stages = [
        {"name": name, "endpoint": endpoint, "estimated_credits": STAGE_COST_OVERRIDES.get((name, variant), cost)}
        for name, endpoint, cost in STAGES[request.operation]
    ]
    cost = sum(stage["estimated_credits"] for stage in stages)
    result = {
        "provider": "tripo", "api_version": "v3", "operation": request.operation,
        "stages": stages, "estimated_credits": cost, "max_credits": request.max_credits,
        "within_budget": cost <= request.max_credits,
        "budget_scope": "Client estimate guard; not a server-enforced spending cap",
        "price_source": PRICE_SOURCE, "price_checked": PRICE_CHECKED,
    }
    if request.operation == "segment":
        result.update(
            model=SEGMENT_MODEL, segmentation_granularity=request.segmentation_granularity,
            split_by_connectivity=request.split_by_connectivity,
        )
        for field in ("segmentation_reference", "segmentation_prompt"):
            if getattr(request, field):
                result[field] = getattr(request, field)
        if request.segmentation_mode != "part":
            result["segmentation_mode"] = request.segmentation_mode
    elif request.operation == "smartsegment":
        result.update(model="smartsegment", smartsegment_granularity=request.smartsegment_granularity)
        if request.smartsegment_hint:
            result["smartsegment_hint"] = request.smartsegment_hint
    elif request.operation == "texture":
        result.update(
            model=request.texture_model, texture_model=request.texture_model,
            texture_quality=request.texture_quality, texture_pbr=request.texture_pbr,
        )
        if request.texture_model != "v3.0-20250812":
            result["texture_delight"] = request.texture_delight
        if request.texture_text:
            result["texture_text"] = request.texture_text
        if source_manifest is not None:
            generation = _source_generation_task(source_manifest)
            result["texture_input"] = "generation_task" if generation else "uploaded_glb"
            if generation:
                result["source_generation_task_id"] = generation
    else:
        model, body = rig_choice(request, source_manifest)
        result.update(model=model, rig_model=model, rig_type=body)
        if request.operation == "animate":
            result.update(animation=request.animation, animate_in_place=request.animate_in_place,
                          animation_preset=animation_preset(request.animation, model, body))
            if source_manifest is not None:
                result.update(_inherited_orientation(source_manifest))
        else:
            result.update(_orientation(request.rig_forward_axis), rig_spec=request.rig_spec)
    return result


def _source_generation_task(source_manifest):
    """Texturing an unprocessed Tripo generation keeps the vendor geometry/parts; anything else is uploaded."""
    if source_manifest.get("remote_processing") or source_manifest.get("local_processing") or source_manifest.get("edits"):
        return None
    generation = source_manifest.get("remote_generation") or {}
    task = generation.get("task_id") if isinstance(generation, dict) else None
    return _task_id(task) if task else None


def _reference_image(root, value):
    path = Path(value).expanduser()
    path = (path if path.is_absolute() else Path(root) / path).resolve()
    validate_image(path)
    return path


def _generation_reference(folder):
    """The picture this model was generated from: Tripo or bridge naming, single image or front view."""
    names = [f"{stem}{suffix}" for stem in ("reference-image", "reference", "reference-front") for suffix in (".png", ".jpg", ".jpeg")]
    path = next((folder / name for name in names if (folder / name).is_file()), None)
    if path is not None:
        validate_image(path)
    return path


def _references(root, request, out, source_glb, saved):
    """Images sent with the request. A resume uses the copies kept beside the checkpoint, not the original files."""
    if saved:
        paths = {key: out / item["file"] for key, item in saved.items()}
        if any(not path.is_file() or _file_digest(path) != saved[key]["sha256"] for key, path in paths.items()):
            raise TripoError("A saved reference image changed or is missing; cannot certify the recorded request")
        return paths
    if request.operation == "segment" and request.segmentation_reference:
        return {"ref": _reference_image(root, request.segmentation_reference)}
    if request.operation == "texture" and not request.texture_text:
        path = (_reference_image(root, request.texture_reference) if request.texture_reference
                else _generation_reference(source_glb.parent))
        return {"texture": path} if path else {}
    return {}


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _task_id(value):
    if (
        not isinstance(value, str) or not value or len(value) > 200
        or any(not (c.isascii() and (c.isalnum() or c in "_-")) for c in value)
    ):
        raise TripoError("Missing or invalid Tripo task ID; no replacement task was submitted")
    return value


def _credit(value):
    return (
        isinstance(value, (int, float)) and not isinstance(value, bool)
        and math.isfinite(value) and value >= 0
    )


def _accounting(record):
    stages = record["stages"]
    reported = [stage["credits_consumed"] for stage in stages if "credits_consumed" in stage]
    record["credits_consumed"] = sum(reported)
    record["credits_fully_reported"] = all(
        "credits_consumed" in stage for stage in stages if stage["estimated_credits"]
    )
    record["reported_over_budget"] = record["credits_consumed"] > record["max_credits"]


def _public(record):
    """The uploaded file token and vendor result URLs never leave the private checkpoint."""
    result = {key: value for key, value in record.items() if key in PUBLIC_FIELDS}
    result["stages"] = [
        {key: value for key, value in stage.items() if key in PUBLIC_STAGE_FIELDS}
        for stage in record["stages"]
    ]
    return result


def _persist(checkpoint, record):
    record["updated_at"] = now()
    _accounting(record)
    write_json(checkpoint, record)


def _prepared_rig_input(source, out, checkpoint, record):
    target = out / "rig-input.glb"
    if record.get("prepared_sha256"):
        if (
            record.get("prepared_file") != target.name or not target.is_file()
            or _file_digest(target) != record["prepared_sha256"]
        ):
            raise TripoError("Prepared rig input changed or is missing; cannot certify the recorded upload")
    else:
        if record.get("file_token") or any(stage.get("task_id") for stage in record["stages"]):
            raise TripoError("Recorded rig upload has no prepared input hash; cannot safely resume it")
        rotate_scene_y(source, target, record["input_rotation_y_degrees"])
        if target.stat().st_size > MAX_UPLOAD_MODEL_BYTES:
            raise ValueError("Prepared Tripo rig input must be no larger than 150 MB")
        record.update(prepared_file=target.name, prepared_sha256=_file_digest(target))
        _persist(checkpoint, record)
    return target


def _guard_next_stage(client, record, stage):
    estimate = stage["estimated_credits"]
    if not estimate:
        return
    # An absent vendor cost is not zero: reserve the completed stage's estimate.
    committed = sum(
        previous.get("credits_consumed", previous["estimated_credits"])
        for previous in record["stages"]
        if previous is not stage and previous.get("task_id")
    )
    if committed + estimate > record["max_credits"]:
        raise TripoError("Reported prior cost plus the next stage estimate exceeds max_credits; no next task submitted")
    if client.balance()["balance"] < estimate:
        raise TripoError("Insufficient available Tripo credits for the next processing stage")


def _submit(client, checkpoint, record, stage, payload):
    if stage.get("task_id"):
        _task_id(stage["task_id"])
        return
    if stage["state"] != "pending":
        raise TripoError(
            "Tripo stage submission outcome is unknown; inspect the vendor dashboard before any new request"
        )
    _guard_next_stage(client, record, stage)
    # Tripo returns our own ID in its task history, which finds the task again if the answer is lost.
    payload = payload | {"external_task_id": uuid.uuid4().hex}
    stage.update(state="submitting", request_sha256=_digest(payload), updated_at=now(),
                 external_task_id=payload["external_task_id"], submitting_at=now())
    record["state"] = "submitting"
    _persist(checkpoint, record)
    try:
        response = client.request("POST", stage["endpoint"], payload)
        if not isinstance(response, dict):
            raise TripoError("Tripo returned invalid submission metadata")
        task_id = _task_id(response.get("task_id"))
    except TripoRejected as error:
        # A documented refusal creates no task, so the stage may still be submitted once by a resume.
        stage.update(state="pending", rejection_code=error.code, updated_at=now())
        record["state"] = "rejected"
        # Upload tokens do not live forever, so a later resume uploads the same verified file again.
        record.pop("file_token", None)
        _persist(checkpoint, record)
        raise TripoError(
            f"{error}. No task was created and nothing was charged; resume after correcting the cause"
        ) from None
    except (TripoError, OSError, ValueError):
        # Includes malformed success responses. A killed process leaves "submitting",
        # which is equally ambiguous and must never be interpreted as safe to retry.
        stage.update(state="submission_unknown", updated_at=now())
        record["state"] = "submission_unknown"
        _persist(checkpoint, record)
        raise TripoError(
            "Tripo stage submission outcome is unknown; it was NOT retried. Reconcile it in the vendor dashboard"
        ) from None
    stage.update(task_id=task_id, state="queued", submitted_at=now())
    record["state"] = "queued"
    if stage["name"] == "rig":
        record["rig_task_id"] = task_id
    _persist(checkpoint, record)


def _poll(client, checkpoint, record, stage, deadline):
    while True:
        task = client.task(_task_id(stage.get("task_id")))
        if not isinstance(task, dict):
            raise TripoError("Tripo returned invalid processing task metadata")
        state = task.get("status")
        if state not in {"queued", "running", "success", *TERMINAL_FAILURES}:
            raise TripoError("Unknown Tripo processing status; no replacement task was submitted")
        stage.update(state=state, updated_at=now())
        if _credit(task.get("progress")):
            stage["progress"] = task["progress"]
        if _credit(task.get("credits_consumed")):
            stage["credits_consumed"] = task["credits_consumed"]
        record["state"] = state
        _persist(checkpoint, record)
        if state in TERMINAL_FAILURES:
            raise TripoError(f"Tripo processing ended with status {state}; the known task was not retried")
        if state == "success":
            if task.get("files_expired") is True and stage["name"] != "rig-check":
                raise TripoError(f"{EXPIRED}, so this result can no longer be downloaded")
            output = task.get("output")
            if not isinstance(output, dict):
                raise TripoError("Successful Tripo processing returned invalid output metadata")
            if stage["name"] == "rig-check":
                stage["riggable"] = output.get("riggable") is True
                stage["rig_type"] = output.get("rig_type") if output.get("rig_type") in RIG_TYPES else "unsupported"
                _persist(checkpoint, record)
            return output
        if time.monotonic() >= deadline:
            record["state"] = "waiting"
            _persist(checkpoint, record)
            raise TripoError("Tripo is still processing; use resume-tripo-process for this revision, not a new request")
        time.sleep(2)


def _payload(request, record, stage):
    if stage["name"] == "rig-check":
        return {"input": record["file_token"]}
    if stage["name"] == "rig":
        return {
            "input": record["file_token"], "model": record["rig_model"],
            "rig_type": record["rig_type"], "spec": request.rig_spec, "out_format": "glb",
        }
    if stage["name"] == "animate":
        return {
            "input": record["rig_task_id"],
            "animation": animation_preset(request.animation, record["rig_model"], record["rig_type"]),
            "out_format": "glb", "export_with_geometry": True, "animate_in_place": request.animate_in_place,
        }
    if stage["name"] == "smartsegment":
        payload = {
            "seg_type": "model", "input": record["file_token"], "transform": IDENTITY,
            "granularity": request.smartsegment_granularity,
        }
        if request.smartsegment_hint:
            payload["hint"] = request.smartsegment_hint
        return payload
    if stage["name"] == "texture":
        payload = {
            "input": record.get("source_generation_task_id") or record["file_token"], "model": request.texture_model,
            "texture_quality": request.texture_quality, "pbr": request.texture_pbr,
            "texture_alignment": "original_image",
        }
        if request.texture_model != "v3.0-20250812":
            payload["delight"] = request.texture_delight
        if record.get("texture_file_token"):
            payload["texture_prompt"] = {"image": record["texture_file_token"]}
        elif request.texture_text:
            payload["texture_prompt"] = {"text": request.texture_text}
        return payload
    payload = {
        "input": record["file_token"], "model": SEGMENT_MODEL,
        "segmentation_granularity": request.segmentation_granularity,
        "split_by_connectivity": request.split_by_connectivity,
    }
    if record.get("ref_file_token"):
        payload["ref_image"] = record["ref_file_token"]
    if request.segmentation_prompt:
        payload["prompt"] = request.segmentation_prompt
    if request.segmentation_mode != "part":
        payload["segmentation_mode"] = request.segmentation_mode
    return payload


def process(
    root, request: PostprocessRequest, out, source_glb, source_manifest,
    *, resume=False, client=None, poll_timeout=300,
):
    """Download one processed GLB while retaining every task ID for safe recovery."""
    from .pipeline import validate_glb

    out, source_glb = Path(out), Path(source_glb)
    checkpoint = out / "postprocess-remote.json"
    if resume and not checkpoint.is_file():
        raise TripoError("Nothing was sent to Tripo for this revision; start process again from the parent")
    recorded = read_json(checkpoint) if resume else {}
    proposed = plan(request, source_manifest)
    if not resume and not proposed["within_budget"]:
        raise TripoError("Estimated Tripo processing cost exceeds max_credits")
    validate_glb(source_glb)
    references = _references(root, request, out, source_glb, recorded.get("reference_files"))
    if request.operation == "texture" and not resume and not references and not request.texture_text:
        raise ValueError("The parent keeps no reference image; give texture_reference or texture_text")
    uploads = request.operation != "animate" and not proposed.get("source_generation_task_id")
    if uploads and source_glb.stat().st_size > MAX_UPLOAD_MODEL_BYTES:
        raise ValueError("Tripo model input must be no larger than 150 MB")
    triangles = (source_manifest.get("inspection") or {}).get("triangles") or 0
    if request.operation == "rig" and triangles > MAX_RIG_TRIANGLES:
        raise ValueError(f"Tripo rigs at most {MAX_RIG_TRIANGLES:,} triangles and this model has {triangles:,}; "
                         "make a reduced static revision first")
    source_hash = _file_digest(source_glb)
    source_rig_id = None
    if request.operation == "animate":
        provenance = source_manifest.get("remote_processing") or {}
        if not isinstance(provenance, dict):
            raise TripoError("Animation requires a revision with recorded Tripo rig provenance")
        source_rig_id = _task_id(provenance.get("rig_task_id"))
    # Local adapter defaults must not change the fingerprint of existing paid tasks.
    request_values = request.model_dump(exclude={
        "segmentation_context", "segmentation_view", "segmentation_parts", "bone_map",
    })
    for field, default in LATER_DEFAULTS.items():
        if request_values.get(field) == default:
            request_values.pop(field, None)
    if request.operation != "texture":
        request_values.pop("texture_model", None)
    if request.operation != "rig":
        request_values.pop("rig_forward_axis", None)
    binding = {"request": request_values, "source_rig_task_id": source_rig_id}
    if references:
        binding["references"] = {key: _file_digest(path) for key, path in sorted(references.items())}
    if request.operation == "animate" and any(
        field in source_manifest.get("remote_processing", {}) for field in ORIENTATION_FIELDS
    ):
        binding["source_orientation"] = {field: proposed[field] for field in ORIENTATION_FIELDS}
    request_hash = _digest(binding)
    if resume:
        record = recorded
        if record.get("request_sha256") != request_hash or record.get("source_sha256") != source_hash:
            raise TripoError("Processing request or source changed; cannot resume this recorded operation")
        expected = [(s["name"], s["endpoint"]) for s in proposed["stages"]]
        actual = [(s.get("name"), s.get("endpoint")) for s in record.get("stages", [])]
        if actual != expected or record.get("max_credits") != request.max_credits:
            raise TripoError("Processing checkpoint does not match the requested stages or budget")
        if any(record.get(field) != proposed[field] for field in ORIENTATION_FIELDS if field in proposed):
            raise TripoError("Processing checkpoint orientation does not match the requested source")
        for stage, current in zip(record["stages"], proposed["stages"], strict=True):
            if stage.get("task_id"):
                _task_id(stage["task_id"])
            elif stage.get("state") != "pending":
                client = client or TripoClient(root)
                stage.update(task_id=_task_id(recover_task(client, stage)), state="queued")
                if stage["name"] == "rig":
                    record["rig_task_id"] = stage["task_id"]
                _persist(checkpoint, record)
            else:
                # A price change matters only for what is not submitted yet; paid work keeps its recorded estimate.
                stage["estimated_credits"] = current["estimated_credits"]
    else:
        if checkpoint.exists():
            raise TripoError("Tripo processing is already recorded; resume it instead of submitting again")
        client = client or TripoClient(root)
        if client.balance()["balance"] < proposed["estimated_credits"]:
            raise TripoError("Insufficient available Tripo credits for the estimated processing request")
        record = proposed | {
            "state": "uploading" if request.operation != "animate" else "pending",
            "started_at": now(), "request_sha256": request_hash, "source_sha256": source_hash,
            "stages": [stage | {"state": "pending"} for stage in proposed["stages"]],
        }
        if source_rig_id:
            record["rig_task_id"] = source_rig_id
        for key, path in list(references.items()):
            references[key] = out / f"tripo-reference-{key}{path.suffix.lower()}"
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, references[key])
            record.setdefault("reference_files", {})[key] = {
                "file": references[key].name, "sha256": _file_digest(references[key])}
        if "ref" in references:
            record["segmentation_reference"] = {"file": references["ref"].name, "sha256": _file_digest(references["ref"])}
        if "texture" in references:
            record["texture_reference"] = {"file": references["texture"].name, "sha256": _file_digest(references["texture"])}
        _persist(checkpoint, record)
    upload_source = source_glb
    if request.operation == "rig":
        upload_source = _prepared_rig_input(source_glb, out, checkpoint, record)
    target = out / "generated.glb"
    if (
        target.is_file() and record["stages"][-1].get("state") == "success"
        and record.get("download_sha256") == _file_digest(target)
    ):
        try:
            validate_glb(target)
        except ValueError:
            pass
        else:
            return _public(record)
    client = client or TripoClient(root)
    generation = record.get("source_generation_task_id")
    # Tripo deletes a generation's files after 7 days; the same model is still here to upload.
    if generation and not record["stages"][0].get("task_id") and client.task(generation).get("files_expired") is True:
        record.pop("source_generation_task_id")
        record.update(texture_input="uploaded_glb", source_generation_expired=True)
        _persist(checkpoint, record)
    needs_model = request.operation in ("rig", "segment", "smartsegment") or (
        request.operation == "texture" and not record.get("source_generation_task_id")
    )
    if needs_model and not record.get("file_token"):
        if client.balance()["balance"] < proposed["estimated_credits"]:
            raise TripoError("Insufficient available Tripo credits before model upload")
        record["state"] = "uploading"
        _persist(checkpoint, record)
        record["file_token"] = client.upload_model(upload_source)
        _persist(checkpoint, record)
    for key, token_field in (("ref", "ref_file_token"), ("texture", "texture_file_token")):
        if key in references and not record.get(token_field):
            if any(stage.get("task_id") for stage in record["stages"]):
                raise TripoError("Reference image token missing after submission; cannot certify the recorded request")
            record[token_field] = client.upload(references[key])
            _persist(checkpoint, record)
    deadline = time.monotonic() + poll_timeout
    for stage in record["stages"]:
        if stage["name"] == "rig-check" and stage.get("state") == "success" and "riggable" in stage:
            output = {"riggable": stage["riggable"], "rig_type": stage.get("rig_type")}
        else:
            _submit(client, checkpoint, record, stage, _payload(request, record, stage))
            output = _poll(client, checkpoint, record, stage, deadline)
        if stage["name"] == "rig-check":
            # The check never answers "others", so that choice needs only a riggable model.
            suggested, wanted = output.get("rig_type"), record["rig_type"]
            if output.get("riggable") is not True or (wanted != "others" and suggested != wanted):
                if record["state"] != "not_riggable":
                    record["state"] = "not_riggable"
                    _persist(checkpoint, record)
                reason = f"suggests rig_type {suggested}, not {wanted}" if output.get("riggable") is True else "found no usable body"
                raise TripoError(f"Tripo's free rig check {reason}; no paid rig task was submitted")
            continue
        url = output.get("model_url") or output.get("seg_model_url")
        if stage["name"] == "smartsegment" and isinstance(output.get("prompt"), str):
            record["smartsegment_prompt"] = output["prompt"][:2000]
        if not isinstance(url, str) or not url:
            raise TripoError("Successful Tripo processing has no model_url; resume the known task")
        client.download(url, target)
        try:
            validate_glb(target, self_contained=True)
        except ValueError:
            raise TripoError("Tripo processing result is not a valid GLB; resume the known task") from None
        record.update(state="success", download_sha256=_file_digest(target), downloaded_at=now())
        _persist(checkpoint, record)
    return _public(record)
