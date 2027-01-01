"""A lighter delivery copy of a finished GLB: smaller and JPEG-coded pictures, everything else as it was.

The finished revision stays as it is. The copy lies in its ``packed`` folder with a report and close views of both.
"""

import json
import shutil
import struct
from pathlib import Path

from filelock import FileLock

from .authoring import sha256
from .models import TexturePackRequest
from .pipeline import completed_source, run_logged, validate_glb
from .settings import executable
from .store import now, read_json, write_json

SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg"}
NEAREST, KEPT = 9728, ("unknown", "exact")


def read_glb(path):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    document, rest, chunks = json.loads(raw[20:20 + size]), 20 + size, []
    while rest < len(raw):
        length, kind = struct.unpack_from("<I4s", raw, rest)
        chunks.append((kind, raw[rest + 8:rest + 8 + length]))
        rest += 8 + length
    if [kind for kind, _ in chunks] != [b"BIN\0"] or len(document.get("buffers", [])) != 1:
        raise ValueError("Only a GLB with exactly one embedded buffer can be packed")
    return document, chunks[0][1]


def write_glb(path, document, binary):
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    text += b" " * (-len(text) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(text) + len(binary), len(text), b"JSON") + text
                     + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def piece(document, binary, index):
    view = document["bufferViews"][index]
    start = view.get("byteOffset", 0)
    return binary[start:start + view["byteLength"]]


def picture_roles(document):
    """What each embedded picture is used for: colour, cut-out colour, normal or other data. Others are left alone:
    unknown or several uses, and "exact" ones drawn without smoothing, such as pixel art and palettes."""
    roles, images = {}, document.get("images", [])

    def use(slot, role):
        texture = document["textures"][slot["index"]] if slot else {}
        if "source" in texture:
            sampler = document["samplers"][texture["sampler"]] if "sampler" in texture else {}
            # With an extension this picture only stands in where the better one cannot be read.
            kind = "unknown" if texture.get("extensions") else "exact" if sampler.get("magFilter") == NEAREST else role
            roles.setdefault(texture["source"], set()).add(kind)

    for material in document.get("materials", []):
        surface = material.get("pbrMetallicRoughness", {})
        use(surface.get("baseColorTexture"), "colour" if material.get("alphaMode", "OPAQUE") == "OPAQUE" else "cut-out")
        use(material.get("emissiveTexture"), "colour")
        use(material.get("normalTexture"), "normal")
        use(surface.get("metallicRoughnessTexture"), "data")
        use(material.get("occlusionTexture"), "data")
        for extension in material.get("extensions", {}).values():
            for name, slot in extension.items():
                if name.endswith("Texture") and isinstance(slot, dict) and "index" in slot:
                    use(slot, "unknown")
    views = [image.get("bufferView") for image in images]
    return {index: next(iter(found)) if len(found) == 1 and views.count(views[index]) == 1 else "unknown"
            for index, found in roles.items() if views[index] is not None and images[index].get("mimeType") in SUFFIX}


def view_users(node):
    """Every buffer view that something in this part of the file refers to, also through extensions."""
    for key, value in node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ():
        if key == "bufferView":
            yield value
        yield from view_users(value)


def packed(document, binary, pictures):
    """The same file with other pictures. ``pictures`` maps an image index to its new bytes and type."""
    views, replaced = document["bufferViews"], {document["images"][i]["bufferView"]: new for i, new in pictures.items()}
    if any(view.get("extensions") for view in views):
        raise ValueError("This GLB is already compressed by an extension and cannot be packed")
    if set(replaced) & set(view_users({key: value for key, value in document.items() if key != "images"})):
        raise ValueError("A picture shares its bytes with geometry")
    document, body = json.loads(json.dumps(document)), bytearray()
    for index, view in enumerate(views):
        data = replaced[index][0] if index in replaced else piece({"bufferViews": views}, binary, index)
        body += b"\0" * (-len(body) % 4)
        document["bufferViews"][index].update(byteOffset=len(body), byteLength=len(data))
        body += data
    for index, (_, kind) in pictures.items():
        document["images"][index]["mimeType"] = kind
    body += b"\0" * (-len(body) % 4)
    document["buffers"][0]["byteLength"] = len(body)
    return document, bytes(body)


def pack(root: Path, request: TexturePackRequest):
    source, _, digest = completed_source(root, request.asset_id, request.revision)
    final, last = source.parent / "packed", source.parent / "packed.last"
    with FileLock(source.parent / "packed.lock", timeout=0):
        if last.exists() and not final.exists():  # Stopped between the two renames below.
            last.replace(final)
        work = source.parent / "packed.part"
        shutil.rmtree(work, ignore_errors=True)
        (work / "pictures").mkdir(parents=True)
        validate_glb(source, self_contained=True)
        document, binary = read_glb(source)
        roles, tasks = picture_roles(document), []
        if not roles:
            raise ValueError("This GLB has no embedded PNG or JPEG pictures to pack")
        for index, role in sorted(roles.items()):
            image = document["images"][index]
            name = f"{index:03d}"
            path = work / "pictures" / (name + SUFFIX[image["mimeType"]])
            path.write_bytes(piece(document, binary, image["bufferView"]))
            limit = request.size and (request.size // 2 if role == "data" else request.size)
            tasks.append({"image": index, "name": image.get("name", name), "role": role, "file": str(path),
                          "limit": None if role in KEPT else limit, "keep": role in KEPT, "alpha": role == "cut-out",
                          "quality": min(100, request.quality + (4 if role in ("normal", "data") else 0)),
                          "target": str(work / "pictures" / f"{name}-packed")})
        worker = Path(__file__).with_name("blender_texture_worker.py")
        command = [executable(root, "blender"), "--background", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", "--python", str(worker), "--"]
        write_json(work / "encode.json", {"operation": "encode", "pictures": tasks})
        run_logged([*command, str(work / "encode.json")], work / "blender.log", cwd=root, runtime="blender")
        results, pictures = read_json(work / "encoded.json"), {}
        for item in results:
            old = len(piece(document, binary, document["images"][item["image"]]["bufferView"]))
            new = Path(item["file"]).read_bytes() if item.get("file") else b""
            # A picture that would not get smaller stays as it is, unless it had to shrink in pixels.
            item["bytes_before"], item["bytes"] = old, old
            if new and (len(new) < old or item["pixels"] != item["pixels_before"]):
                pictures[item["image"]] = (new, item["type"])
                item["bytes"] = len(new)
            else:
                item.update(pixels=item["pixels_before"], mean_change=0, type=document["images"][item["image"]]["mimeType"])
            item.pop("file", None)
        document, body = packed(document, binary, pictures)
        write_glb(work / "asset.glb", document, body)
        validate_glb(work / "asset.glb", self_contained=True)
        write_json(work / "views.json", {"operation": "views", "before": str(source), "after": str(work / "asset.glb"), "output": str(work)})
        run_logged([*command, str(work / "views.json")], work / "blender-views.log", cwd=root, runtime="blender")
        before, after = source.stat().st_size, (work / "asset.glb").stat().st_size
        report = {
            "asset_id": request.asset_id, "revision": request.revision, "made_at": now(), "request": request.model_dump(),
            "source_sha256": digest, "sha256": sha256(work / "asset.glb"), "bytes_before": before, "bytes": after,
            "pictures": results, "pictures_not_listed": len(document.get("images", [])) - len(results),
            "estimated_picture_memory_before": round(sum(w * h for w, h in (i["pixels_before"] for i in results)) * 16 / 3),
            "estimated_picture_memory": round(sum(w * h for w, h in (i["pixels"] for i in results)) * 16 / 3),
            "views": ["front", "perspective", "detail"], "visual_review": "pending: compare before-*.png with the same names beside it",
        }
        write_json(work / "report.json", report)
        shutil.rmtree(work / "pictures")
        for name in ("encode.json", "encoded.json", "views.json"):
            (work / name).unlink(missing_ok=True)
        if sha256(source) != digest:
            raise ValueError("The finished asset changed while it was packed")
        shutil.rmtree(last, ignore_errors=True)
        if final.exists():
            final.replace(last)
        try:
            work.replace(final)
        except OSError:
            if last.exists():
                last.replace(final)
            raise
        shutil.rmtree(last, ignore_errors=True)
    return report | {"file": str(final / "asset.glb")}
