"""Persistent jobs. Each submission runs in its own process and survives the caller."""

import os
import subprocess
import sys
import traceback
import uuid
from pathlib import Path

import psutil

from .models import (
    AssessmentRequest,
    AssetSpec,
    BlenderBuildRequest,
    BlenderEditRequest,
    EditRequest,
    MergeAnimationsRequest,
    MotionRequest,
    PostprocessRequest,
    TexturePackRequest,
)
from .pipeline import (
    check_generator,
    edit_asset,
    generate,
    postprocess,
    resume_generation,
    resume_postprocess,
    resume_tripo,
    validate_godot,
)
from .store import Store, child, now, read_json, write_json

AUTHORING_MODELS = {
    "blender-build": BlenderBuildRequest, "blender-edit": BlenderEditRequest, "merge-animations": MergeAnimationsRequest,
}
AUTHORING_RESUMES = {f"resume-{operation}": operation for operation in AUTHORING_MODELS}


def job_dir(root, job_id):
    return child(root / ".assets" / "jobs", job_id)


def processing_request(payload, *, tripo_only=False):
    """Keep legacy Tripo entrypoints explicit after the model default becomes local."""
    return PostprocessRequest.for_tripo(payload) if tripo_only else PostprocessRequest.model_validate(payload)


def validate_processing_resume(root, payload, *, tripo_only=False):
    directory = child(root / ".assets", payload["asset_id"], payload["revision"])
    saved = dict(read_json(directory / "processing.json")["request"])
    # Checkpoints written before provider selection existed contain Tripo work.
    saved.setdefault("provider", "tripo")
    return processing_request(saved, tripo_only=tripo_only)


def submit(root, operation, payload):
    from .resources import resolve

    resource_policy = resolve(root)
    if operation == "generate":
        spec = AssetSpec.model_validate(payload)
        check_generator(spec)
        payload = spec.model_dump()
    elif operation == "edit":
        payload = EditRequest.model_validate(payload).model_dump()
    elif operation == "assess":
        payload = AssessmentRequest.model_validate(payload).model_dump()
        Store(root).revision(payload["asset_id"], payload["revision"])
    elif operation == "pack-textures":
        payload = TexturePackRequest.model_validate(payload).model_dump()
        Store(root).revision(payload["asset_id"], payload["revision"])
    elif operation == "motion":
        payload = MotionRequest.model_validate(payload).model_dump()
    elif operation == "resume-motion":
        from .motion import validate_resume

        validate_resume(root, **payload)
    elif operation in AUTHORING_MODELS:
        payload = AUTHORING_MODELS[operation].model_validate(payload).model_dump()
    elif operation in AUTHORING_RESUMES:
        from .authoring import validate_resume

        validate_resume(root, **payload, operation=AUTHORING_RESUMES[operation])
    elif operation in ("process", "tripo-process"):
        payload = processing_request(payload, tripo_only=operation == "tripo-process").model_dump()
    elif operation in ("resume-process", "resume-tripo-process"):
        validate_processing_resume(root, payload, tripo_only=operation == "resume-tripo-process")
    elif operation == "prepare-segment":
        Store(root).revision(payload["asset_id"], payload["revision"])
    elif operation == "resume-tripo":
        directory = child(root / ".assets", payload["asset_id"], payload["revision"])
        if read_json(directory / "generation.json").get("provider") != "tripo":
            raise ValueError("Only an existing Tripo generation can be resumed")
    elif operation == "resume-generate":
        directory = child(root / ".assets", payload["asset_id"], payload["revision"])
        if read_json(directory / "generation.json").get("provider") not in ("local", "tripo"):
            raise ValueError("Only an existing local or Tripo generation can be resumed")
    elif operation != "godot":
        raise ValueError("Unsupported operation")
    job_id = uuid.uuid4().hex
    directory = job_dir(root, job_id)
    directory.mkdir(parents=True)
    record = {
        "job_id": job_id,
        "operation": operation,
        "payload": payload,
        "state": "queued",
        "created_at": now(),
        "resource_policy_at_submission": resource_policy,
    }
    write_json(directory / "job.json", record)
    environment = os.environ.copy()
    environment["ASSET_AUTO_ROOT"] = str(root)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with (directory / "worker.log").open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "asset_auto.cli", "_worker", job_id],
            cwd=root,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            start_new_session=os.name != "nt",
        )
    return {"job_id": job_id, "pid": process.pid, "state": "submitted"}


def status(root, job_id):
    path = job_dir(root, job_id) / "job.json"
    record = read_json(path)
    if record["state"] == "running" and record.get("process_created_at"):
        try:
            process = psutil.Process(record["pid"])
            alive = (
                process.create_time() == record["process_created_at"]
                and process.status() != psutil.STATUS_ZOMBIE
            )
        except psutil.NoSuchProcess:
            alive = False
        if not alive:
            # Re-read in case completion was written while checking the process.
            record = read_json(path)
            if record["state"] == "running":
                record.update(
                    state="interrupted",
                    error="Worker process exited before recording completion",
                    finished_at=now(),
                )
                write_json(path, record)
    return record


def run(root: Path, job_id):
    directory = job_dir(root, job_id)
    record = read_json(directory / "job.json")
    if record["state"] != "queued":
        raise ValueError("Job has already started; submit a new job to retry")
    record.update(
        state="running", pid=os.getpid(), started_at=now(), process_created_at=psutil.Process().create_time()
    )
    write_json(directory / "job.json", record)

    def save_recovery(recovery):
        record["recovery"] = recovery
        write_json(directory / "job.json", record)

    from .runtime_execution import progress_observer

    def save_resource_progress(progress):
        record["resource_progress"] = progress
        write_json(directory / "job.json", record)

    resource_token = progress_observer.set(save_resource_progress)
    try:
        from .resources import apply_process_resources

        record["resource_process"] = apply_process_resources(root)
        write_json(directory / "job.json", record)
        if record["operation"] == "generate":
            result = generate(root, AssetSpec.model_validate(record["payload"]), on_revision=save_recovery)
        elif record["operation"] == "edit":
            result = edit_asset(root, EditRequest.model_validate(record["payload"]))
        elif record["operation"] == "assess":
            from .assessment import assess

            result = assess(root, AssessmentRequest.model_validate(record["payload"]))
        elif record["operation"] == "pack-textures":
            from .texture_pack import pack

            result = pack(root, TexturePackRequest.model_validate(record["payload"]))
        elif record["operation"] == "motion":
            from .motion import generate as generate_motion

            result = generate_motion(root, MotionRequest.model_validate(record["payload"]), on_revision=save_recovery)
        elif record["operation"] == "resume-motion":
            from .motion import resume as resume_motion

            result = resume_motion(root, **record["payload"])
        elif record["operation"] in AUTHORING_MODELS:
            from .authoring import start

            operation = record["operation"]
            request = AUTHORING_MODELS[operation].model_validate(record["payload"])
            result = start(root, request, operation, on_revision=save_recovery)
        elif record["operation"] in AUTHORING_RESUMES:
            from .authoring import resume_authoring, validate_resume

            operation = AUTHORING_RESUMES[record["operation"]]
            validate_resume(root, **record["payload"], operation=operation)
            result = resume_authoring(root, **record["payload"], operation=operation)
        elif record["operation"] in ("process", "tripo-process"):
            request = processing_request(record["payload"], tripo_only=record["operation"] == "tripo-process")
            result = postprocess(root, request, on_revision=save_recovery)
        elif record["operation"] in ("resume-process", "resume-tripo-process"):
            validate_processing_resume(root, record["payload"], tripo_only=record["operation"] == "resume-tripo-process")
            result = resume_postprocess(root, **record["payload"])
        elif record["operation"] == "prepare-segment":
            from .pipeline import prepare_segmentation

            result = prepare_segmentation(root, **record["payload"])
        elif record["operation"] == "resume-tripo":
            result = resume_tripo(root, **record["payload"])
        elif record["operation"] == "resume-generate":
            result = resume_generation(root, **record["payload"])
        elif record["operation"] == "godot":
            result = validate_godot(root, **record["payload"])
        else:
            raise ValueError("Unsupported operation")
        record.update(state="succeeded", result=result)
    except Exception as error:  # noqa: BLE001 -- persist worker failures at the process boundary
        record.update(state="failed", error=str(error))
        traceback.print_exc()
    finally:
        progress_observer.reset(resource_token)
    record["finished_at"] = now()
    write_json(directory / "job.json", record)
    return record
