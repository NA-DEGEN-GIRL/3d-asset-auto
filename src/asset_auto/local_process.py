"""Local postprocessing dispatch, with immutable inputs and recoverable outputs.

Rig and segment inference runs as comfy-bridge tasks. The idle/walk/run presets
are Blender keyframes made here and use no model.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from pathlib import Path

from . import comfy_bridge
from .pipeline import validate_glb
from .store import now, read_json, write_json

CONTEXT_SCHEMA = "asset-auto-segment-views-v2"


def _sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backend(request):
    if request.operation == "segment":
        return "geosam2" if request.segmentation_parts else "cpu_shape"
    return {"rig": "skintokens", "animate": "procedural-biped-ik-v1"}[request.operation]


def plan(root, request, source_manifest=None):
    if request.provider != "local":
        raise ValueError("Local processing requires provider: local")
    result = {"provider": "local", "operation": request.operation, "backend": backend(request),
              "estimated_credits": 0, "paid": False}
    if request.operation == "animate":
        from .settings import executable

        try:
            result["installation"] = {"available": True, "blender": executable(root, "blender")}
        except FileNotFoundError as error:
            result["installation"] = {"available": False, "reason": str(error)}
        result.update(animation=request.animation, bone_map=request.bone_map,
                      bone_mapping="explicit observed map or recognized bone names",
                      motion_method="local procedural inverse kinematics; not captured motion")
        return result
    result.update(client=comfy_bridge.capability(root), sends_input_to="the operator's own Comfy3D gateway")
    if request.segmentation_parts:
        result.update(seed_view=request.segmentation_view, context=request.segmentation_context,
                      prompted_parts=[part.name for part in request.segmentation_parts])
        if source_manifest is not None:
            from .store import Store

            source = Store(root).revision(request.asset_id, request.revision) / "asset.glb"
            path, _ = segment_context(root, request.segmentation_context, source)
            result["context"] = str(path)
    return result


def prepare_views(root, source_glb, out):
    """Twelve numbered pictures of the exact GLB. The agent marks parts on one of them.

    Returns None when the job recorded in this folder ended without a result; the caller then uses a new folder.
    """
    if (out / "context.json").is_file():
        try:
            path, context = segment_context(root, out, source_glb)
        except (ValueError, KeyError, OSError):
            return None
        return context | {"context": str(path), "images": [str(out / image["file"]) for image in context["images"]]}
    checkpoint = out / comfy_bridge.CHECKPOINT
    if checkpoint.is_file() and read_json(checkpoint).get("state") in ("not_submitted", "failed", "not_found"):
        return None
    record, folder, receipt = comfy_bridge.run_task(root, out, ["views", str(source_glb)], resume_with="prepare-segment")
    images = []
    for index in range(12):
        path = comfy_bridge.result_file(folder, receipt, f"color_{index:04d}.png")
        images.append({"view": index, "file": path.relative_to(out).as_posix(), "sha256": _sha(path)})
    context = {"schema": CONTEXT_SCHEMA, "source_sha256": _sha(source_glb), "views_id": record["request_id"],
               "resolution": 1024, "images": images}
    write_json(out / "context.json", context)
    return context | {"context": str(out / "context.json"), "images": [str(out / image["file"]) for image in images]}


def segment_context(root, path, source_glb):
    path = Path(path).expanduser()
    path = (path if path.is_absolute() else Path(root) / path).resolve()
    path = path / "context.json" if path.is_dir() else path
    data = read_json(path)
    if data.get("schema") != CONTEXT_SCHEMA:
        raise ValueError("Unsupported segmentation context; run prepare-segment again")
    if data.get("source_sha256") != _sha(source_glb):
        raise ValueError("Segmentation context does not match the exact source GLB")
    for image in data["images"]:
        file = path.parent / image["file"]
        # The points are pixels of these pictures.
        if not file.is_file() or _sha(file) != image["sha256"]:
            raise ValueError(f"Segmentation context picture changed or is missing: {image['file']}")
    return path, data


def mesh_objects(path):
    """How many objects of the GLB carry a mesh."""
    with Path(path).open("rb") as stream:
        length = struct.unpack("<12xI4x", stream.read(20))[0]
        document = json.loads(stream.read(length))
    return sum("mesh" in node for node in document.get("nodes", []))


def _rig_parts(root, out, action, **files):
    from .pipeline import run_logged
    from .settings import executable

    request = out / f"rig-{action}-request.json"
    write_json(request, {"action": action, **{name: str(path) for name, path in files.items()}})
    run_logged([executable(root, "blender"), "--background", "--factory-startup", "--disable-autoexec",
                "--python-exit-code", "1", "--python", str(Path(__file__).with_name("blender_rig_parts_worker.py")),
                "--", str(request)], out / f"rig-{action}.log", cwd=root, runtime="blender")


def rig(root, request, out, source_glb, source_manifest):
    result = {"backend": backend(request), "learned_inference": True, "rig_review": "pending"}
    parts, sent = mesh_objects(source_glb), source_glb
    if parts > 1:
        # SkinTokens stops on more than one mesh. It gets a joined copy, and its weights return to the separate parts.
        sent, blend = out / "rig-input.glb", source_glb.with_name("source.blend")
        if _sha(blend) != source_manifest["files"]["source.blend"]["sha256"]:
            raise ValueError("The parent's source.blend changed after completion; import the change as a new revision first")
        if not sent.is_file():
            unfinished = out / "rig-input.part.glb"
            _rig_parts(root, out, "join", source=source_glb, output=unfinished)
            unfinished.replace(sent)
    _, folder, receipt = comfy_bridge.run_task(root, out, ["rig", str(sent)])
    rigged = comfy_bridge.result_file(folder, receipt, "rigged.glb")
    validate_glb(rigged, self_contained=True)
    if parts > 1:
        _rig_parts(root, out, "restore", source=blend, rigged=rigged, output=out / "generated.blend")
        return result | {"generated_file": "generated.blend", "rigged_as_one_mesh": parts}
    shutil.copy2(rigged, out / "generated.glb")
    return result


def segment(root, request, out, source_glb, context):
    if request.segmentation_parts:
        points = out / "points.json"
        write_json(points, [part.model_dump(mode="json") for part in request.segmentation_parts])
        arguments = ["segment", context["views_id"], "--parts", str(points), "--view", str(request.segmentation_view)]
        names = "agent points on an observed view"
    else:
        arguments = ["segment", str(source_glb)]
        names = "numbered by size; no meaning until an agent looks at the parts"
    record, folder, receipt = comfy_bridge.run_task(root, out, arguments)
    result = comfy_bridge.result_file(folder, receipt, "generated.glb")
    validate_glb(result, self_contained=True)
    shutil.copy2(result, out / "generated.glb")
    info = receipt.get("info") or {}
    warnings = list(record["warnings"])
    if info.get("unclassified"):
        warnings.append(f"Segmentation left {info['unclassified']} faces unclassified; inspect part boundaries and names.")
    return {"backend": backend(request), "learned_inference": bool(request.segmentation_parts), "warnings": warnings,
            "semantic_names_source": names, "semantic_review": "pending", "unclassified_faces": info.get("unclassified")}


def process(root, request, out, source_glb, source_manifest, *, resume=False):
    if request.provider != "local":
        raise ValueError("Local processing requires provider: local")
    root, out, source_glb = Path(root), Path(out), Path(source_glb)
    binding, context = {"source_sha256": _sha(source_glb), "request": request.model_dump()}, None
    if request.segmentation_parts:
        # The child keeps the context it was started with, so a resume does not need the preparation folder.
        context_path = out / "segment-context.json"
        if context_path.is_file():
            context = read_json(context_path)
        else:
            context_path, context = segment_context(root, request.segmentation_context, source_glb)
        binding["context_sha256"] = _sha(context_path)
    digest = hashlib.sha256(json.dumps(binding, sort_keys=True).encode()).hexdigest()
    checkpoint = out / "local-process.json"
    if checkpoint.exists():
        record = read_json(checkpoint)
        if record.get("binding_sha256") != digest:
            raise ValueError("Local processing source, request or prepared context changed")
        if record.get("state") == "generated":
            name = record.get("generated_file")
            if name not in ("generated.glb", "generated.blend"):
                raise ValueError("Invalid recorded local output")
            if not (out / name).is_file() or _sha(out / name) != record.get("generated_sha256"):
                raise ValueError("Recorded local output changed or is missing")
            return record
        if not resume:
            raise ValueError("Local processing already started; use resume-process for this revision")
        if (request.operation != "animate" and record.get("inference") != "comfy-bridge"
                and not (out / comfy_bridge.CHECKPOINT).is_file()):
            raise ValueError("This run was started with local models that this version no longer has, and no bridge job "
                             "exists for it; start process again from the parent revision")
    record = {
        "provider": "local", "operation": request.operation, "backend": backend(request),
        "binding_sha256": digest, "source_sha256": binding["source_sha256"],
        "credits_consumed": 0, "state": "running", "started_at": now(),
    }
    if request.operation != "animate":
        record["inference"] = "comfy-bridge"
    out.mkdir(parents=True, exist_ok=True)
    if context is not None and context_path != out / "segment-context.json":
        shutil.copyfile(context_path, out / "segment-context.json")
    write_json(checkpoint, record)
    if request.operation == "animate":
        from .local_motion import generate

        result = generate(root, request, out, source_glb)
    else:
        result = (rig(root, request, out, source_glb, source_manifest) if request.operation == "rig"
                  else segment(root, request, out, source_glb, context))
        result["bridge"] = comfy_bridge.provenance(read_json(out / comfy_bridge.CHECKPOINT))
    name = result.get("generated_file", "generated.glb")
    if name not in ("generated.glb", "generated.blend") or not (out / name).is_file():
        raise RuntimeError("Local backend did not produce its recorded output")
    if _sha(source_glb) != binding["source_sha256"]:
        raise RuntimeError("Local backend changed its completed source asset")
    record.update(result)
    record.update(provider="local", operation=request.operation, state="generated", credits_consumed=0,
                  binding_sha256=digest, source_sha256=binding["source_sha256"],
                  generated_file=name, generated_sha256=_sha(out / name), finished_at=now())
    write_json(checkpoint, record)
    return record
