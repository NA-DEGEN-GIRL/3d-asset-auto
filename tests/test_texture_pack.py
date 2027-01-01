"""Packing a finished GLB: what a picture is for, and bytes that must not change. Blender is replaced."""

import json
import struct
from pathlib import Path

import pytest
from pydantic import ValidationError

from asset_auto import jobs, texture_pack
from asset_auto.authoring import sha256
from asset_auto.models import TexturePackRequest
from asset_auto.store import read_json, write_json

PICTURES = {"wood": b"W" * 501, "leaf": b"L" * 302, "bump": b"N" * 403, "rough": b"R" * 204, "both": b"B" * 105}


def asset(root, **changes):
    """Geometry between pictures, as exporters write it."""
    parts = [b"geometry-one", *PICTURES.values(), b"geometry-two!"]
    body, views = b"", []
    for part in parts:
        body += b"\0" * (-len(body) % 4)
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": len(part)})
        body += part
    body += b"\0" * (-len(body) % 4)

    def slot(index):
        return {"index": index}

    document = {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(body)}], "bufferViews": views,
        "accessors": [{"bufferView": 0, "count": 1}, {"bufferView": 6, "count": 1}],
        "images": [{"name": name, "mimeType": "image/png", "bufferView": index + 1} for index, name in enumerate(PICTURES)],
        "textures": [{"source": index} for index in range(5)],
        "materials": [
            {"pbrMetallicRoughness": {"baseColorTexture": slot(0), "metallicRoughnessTexture": slot(3)},
             "normalTexture": slot(2), "occlusionTexture": slot(3)},
            {"alphaMode": "MASK", "pbrMetallicRoughness": {"baseColorTexture": slot(1)}},
            {"pbrMetallicRoughness": {"baseColorTexture": slot(4)}, "normalTexture": slot(4)},
        ],
    } | changes
    folder = root / ".assets/prop/r1"
    folder.mkdir(parents=True)
    texture_pack.write_glb(folder / "asset.glb", document, body)
    write_json(folder / "manifest.json", {"asset_id": "prop", "revision": "r1", "created_at": "2027-01-01T00:00:00+00:00",
                                          "files": {"asset.glb": {"sha256": sha256(folder / "asset.glb")}}})
    return folder


@pytest.fixture
def blender(monkeypatch):
    """Answers the two Blender calls; every picture gets 50 bytes except the one named wood."""
    calls = []

    def run(command, log, **_):
        request = read_json(Path(command[-1]))
        calls.append(request)
        if request["operation"] == "encode":
            results = []
            for task in request["pictures"]:
                result = {key: task[key] for key in ("image", "name", "role")} | {"pixels_before": [2048, 1024], "pixels": [2048, 1024]}
                if not task["keep"]:
                    Path(task["target"]).write_bytes(b"x" * (999 if task["name"] == "wood" else 50))
                    result |= {"file": task["target"], "type": "image/png" if task["alpha"] else "image/jpeg", "mean_change": 1}
                results.append(result)
            write_json(Path(command[-1]).with_name("encoded.json"), results)

    monkeypatch.setattr(texture_pack, "run_logged", run)
    monkeypatch.setattr(texture_pack, "executable", lambda *_: "blender")
    return calls


def test_only_pictures_change(tmp_path, blender):
    folder = asset(tmp_path)
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    report = texture_pack.pack(tmp_path, TexturePackRequest(asset_id="prop", revision="r1", size=1024))
    assert {name: (folder / name).read_bytes() for name in before} == before

    asked = {task["name"]: task for task in blender[0]["pictures"]}
    assert {name: task["role"] for name, task in asked.items()} == {
        "wood": "colour", "leaf": "cut-out", "bump": "normal", "rough": "data", "both": "unknown"}
    assert {name: task["limit"] for name, task in asked.items()} == {
        "wood": 1024, "leaf": 1024, "bump": 1024, "rough": 512, "both": None}
    assert asked["leaf"]["alpha"] and asked["bump"]["quality"] > asked["wood"]["quality"]

    old, old_bytes = texture_pack.read_glb(folder / "asset.glb")
    new, new_bytes = texture_pack.read_glb(folder / "packed/asset.glb")
    found = [texture_pack.piece(new, new_bytes, image["bufferView"]) for image in new["images"]]
    # A picture that would grow, and one with two uses, stay as they were.
    assert found == [PICTURES["wood"], b"x" * 50, b"x" * 50, b"x" * 50, PICTURES["both"]]
    assert [image["mimeType"] for image in new["images"]] == [
        "image/png", "image/png", "image/jpeg", "image/jpeg", "image/png"]
    for accessor in old["accessors"]:
        assert texture_pack.piece(new, new_bytes, accessor["bufferView"]) == texture_pack.piece(old, old_bytes, accessor["bufferView"])
    assert new["materials"] == old["materials"] and report["bytes"] < report["bytes_before"]
    assert report["sha256"] == sha256(folder / "packed/asset.glb") and report["visual_review"].startswith("pending")
    assert not (folder / "packed.part").exists() and read_json(folder / "packed/report.json")["source_sha256"] == report["source_sha256"]


def test_pixel_art_stays_exact(tmp_path, blender):
    asset(tmp_path, textures=[{"source": index, "sampler": int(index == 2)} for index in range(5)],
          samplers=[{"magFilter": 9729}, {"magFilter": 9728}])
    texture_pack.pack(tmp_path, TexturePackRequest(asset_id="prop", revision="r1", size=64))
    asked = {task["name"]: task for task in blender[0]["pictures"]}
    assert asked["bump"]["role"] == "exact" and asked["bump"]["keep"] and asked["bump"]["limit"] is None
    assert asked["wood"]["role"] == "colour"


def test_failure_keeps_the_last_copy(tmp_path, blender, monkeypatch):
    folder = asset(tmp_path)
    request = TexturePackRequest(asset_id="prop", revision="r1")
    texture_pack.pack(tmp_path, request)
    last = (folder / "packed/asset.glb").read_bytes()

    def fail(*_, **__):
        raise RuntimeError("Blender stopped")

    monkeypatch.setattr(texture_pack, "run_logged", fail)
    with pytest.raises(RuntimeError, match="Blender stopped"):
        texture_pack.pack(tmp_path, request)
    assert (folder / "packed/asset.glb").read_bytes() == last


def test_stopped_or_blocked_exchange_keeps_the_last_copy(tmp_path, blender, monkeypatch):
    folder = asset(tmp_path)
    request = TexturePackRequest(asset_id="prop", revision="r1")
    texture_pack.pack(tmp_path, request)
    last, rename = (folder / "packed/asset.glb").read_bytes(), Path.replace

    def blocked(path, target):
        if path.name == "packed.part":
            raise PermissionError("in use")
        return rename(path, target)

    monkeypatch.setattr(Path, "replace", blocked)
    with pytest.raises(PermissionError):
        texture_pack.pack(tmp_path, request)
    monkeypatch.undo()
    assert (folder / "packed/asset.glb").read_bytes() == last and not (folder / "packed.last").exists()

    # Ended after the old copy was set aside: the next run finds it, even if that run fails.
    (folder / "packed").rename(folder / "packed.last")
    monkeypatch.setattr(texture_pack, "executable", lambda *_: "blender")
    monkeypatch.setattr(texture_pack, "run_logged", lambda *_, **__: (_ for _ in ()).throw(RuntimeError("Blender stopped")))
    with pytest.raises(RuntimeError, match="Blender stopped"):
        texture_pack.pack(tmp_path, request)
    assert (folder / "packed/asset.glb").read_bytes() == last


def test_stand_in_for_a_better_picture_stays(tmp_path, blender):
    asset(tmp_path, textures=[{"source": index} | ({"extensions": {"KHR_texture_basisu": {"source": 0}}} if index == 2 else {})
                              for index in range(5)])
    texture_pack.pack(tmp_path, TexturePackRequest(asset_id="prop", revision="r1"))
    assert {task["name"]: task["role"] for task in blender[0]["pictures"]}["bump"] == "unknown"


@pytest.mark.parametrize("changes,message", [
    ({"images": [], "textures": [], "materials": []}, "no embedded"),
    ({"materials": []}, "no embedded"),
    ({"accessors": [{"bufferView": 3, "count": 1}]}, "shares its bytes"),
    ({"accessors": [{"bufferView": 0, "count": 1, "sparse": {"values": {"bufferView": 3}}}]}, "shares its bytes"),
])
def test_refuses_what_it_cannot_keep(tmp_path, blender, changes, message):
    folder = asset(tmp_path, **changes)
    with pytest.raises(ValueError, match=message):
        texture_pack.pack(tmp_path, TexturePackRequest(asset_id="prop", revision="r1"))
    assert not (folder / "packed").exists()


def test_changed_source_is_refused(tmp_path, blender):
    folder = asset(tmp_path)
    raw = bytearray((folder / "asset.glb").read_bytes())
    raw[-1] ^= 1
    (folder / "asset.glb").write_bytes(raw)
    with pytest.raises(ValueError, match="changed after completion"):
        texture_pack.pack(tmp_path, TexturePackRequest(asset_id="prop", revision="r1"))
    assert not blender


def test_request_and_job(tmp_path, monkeypatch):
    for wrong in ({"size": 8}, {"quality": 20}, {"format": "webp"}):
        with pytest.raises(ValidationError):
            TexturePackRequest(asset_id="prop", revision="r1", **wrong)
    started = []
    monkeypatch.setattr(jobs.subprocess, "Popen", lambda *args, **_: started.append(args))
    with pytest.raises(FileNotFoundError):
        jobs.submit(tmp_path, "pack-textures", {"asset_id": "prop", "revision": "r1"})
    assert not started


def test_header_is_a_valid_glb(tmp_path):
    texture_pack.write_glb(tmp_path / "a.glb", {"asset": {"version": "2.0"}, "buffers": [{"byteLength": 4}]}, b"1234")
    raw = (tmp_path / "a.glb").read_bytes()
    assert struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw))
    document, body = texture_pack.read_glb(tmp_path / "a.glb")
    assert body == b"1234" and json.dumps(document)
