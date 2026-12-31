"""Exercise the optional headless Three.js exporter, including its Node-only image path."""

import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPORTER = ROOT / ".agents/skills/3d-assets/scripts/direct/three_export.mjs"


@pytest.fixture
def export(tmp_path):
    node = shutil.which("node")
    if not node or not (ROOT / "web/node_modules/three/package.json").exists():
        pytest.skip("optional Three.js authoring environment is absent")
    probe = "parseInt(process.versions.node) >= 22 && typeof require('node:zlib').crc32 === 'function'"
    if subprocess.check_output([node, "-p", probe], text=True).strip() != "true":
        pytest.skip("Three.js authoring needs Node 22+ with zlib.crc32")
    folder = tmp_path / "folder # outside web"
    folder.mkdir()
    shutil.copy2(EXPORTER, folder / EXPORTER.name)
    (folder / "params.json").write_text('{"height": 2}', encoding="utf-8-sig")

    def run(script):
        (folder / "build.mjs").write_text(script, encoding="utf-8")
        return subprocess.run([node, str(folder / EXPORTER.name), str(ROOT)], cwd=folder,
                              capture_output=True, timeout=30, text=True, check=False)

    return folder, run


def test_binary_export_keeps_hierarchy_and_rgba_bytes(export):
    folder, run = export
    result = run("""
export default async function build({ THREE: T, params, addon }) {
  const { mergeVertices } = await addon('utils/BufferGeometryUtils.js');
  const scene = new T.Scene(), root = new T.Group(), hinge = new T.Group();
  root.name = 'gate';
  root.scale.y = params.height / 1.6;
  scene.add(root);
  hinge.name = 'hinge';
  hinge.position.set(-1, 0, .25);
  root.add(hinge);
  const map = new T.DataTexture(new Uint8Array([255, 0, 0, 255, 0, 90, 255, 100]), 1, 2);
  map.colorSpace = T.SRGBColorSpace;
  const leaf = new T.Mesh(mergeVertices(new T.BoxGeometry(1, 1.6, .1)),
                          new T.MeshStandardMaterial({map, alphaTest: .5}));
  leaf.name = 'leaf';
  leaf.position.set(.5, .8, 0);
  hinge.add(leaf);
  return scene;
}
""")
    assert result.returncode == 0, result.stderr
    glb = (folder / "asset.glb").read_bytes()
    assert struct.unpack_from("<4sII", glb) == (b"glTF", 2, len(glb))
    size = struct.unpack_from("<I", glb, 12)[0]
    data = json.loads(glb[20:20 + size])
    nodes = data["nodes"]
    root = nodes[data["scenes"][0]["nodes"][0]]
    assert root["name"] == "gate" and root["matrix"][5] == 1.25
    hinge = nodes[root["children"][0]]
    assert hinge["name"] == "hinge"
    leaf = nodes[hinge["children"][0]]
    assert leaf["name"] == "leaf" and leaf["matrix"][12:15] == [.5, .8, 0]
    assert hinge["matrix"][12:15] == [-1, 0, .25]
    assert data["materials"][0]["alphaMode"] == "MASK"
    image, = data["images"]
    assert image["mimeType"] == "image/png" and "uri" not in image
    view = data["bufferViews"][image["bufferView"]]
    start = 28 + size + view.get("byteOffset", 0)
    png = glb[start:start + view["byteLength"]]
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack_from(">II", png, 16) == (1, 2)
    assert zlib.decompress(png[41:]) == bytes([0, 255, 0, 0, 255, 0, 0, 90, 255, 100])
    author = json.loads((folder / "author.json").read_text(encoding="utf-8"))
    assert author["author"] == "three" and author["meshes"] == 1


@pytest.mark.parametrize(("change", "error"), [
    ("g.attributes.position.setX(0, NaN)", "Invalid position"),
    ("g.index.setX(0, 999)", "Invalid triangles"),
    ("g.setDrawRange(0, 3)", "active drawRange"),
    ("g.setIndex([])", "Invalid triangles"),
    ("const s = new T.Scene(); s.scale.setScalar(2); return s.add(new T.Mesh(g, m))", "Scene transform"),
    ("return new T.Scene().add(new T.Mesh(g, new T.MeshPhysicalMaterial()))", "MeshStandardMaterial"),
    ("return new T.Scene().add(new T.PointLight())", "cameras and lights"),
    ("g.clearGroups(); return new T.Scene().add(new T.Mesh(g, [m]))", "cover every triangle"),
    ("m.onBeforeCompile = () => {}", "custom shaders"),
    ("m.map = new T.DataTexture(new Uint8Array(4), 1, 1)", "SRGBColorSpace"),
])
def test_invalid_mesh_or_silent_material_loss_fails_before_writing(export, change, error):
    folder, run = export
    result = run("""
export default function build({ THREE: T }) {
  const g = new T.BoxGeometry(), m = new T.MeshStandardMaterial();
  """ + change + """;
  return new T.Scene().add(new T.Mesh(g, m));
}
""")
    assert result.returncode != 0 and error in result.stderr
    assert not (folder / "asset.glb").exists()
