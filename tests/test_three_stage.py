"""The Three.js kit and the checks that the stage makes before it starts a browser. scripts/smoke_three_stage.py runs the rest."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from asset_auto import settings

ROOT = Path(__file__).resolve().parents[1]
THREE = ROOT / "web/node_modules/three"
SKILL = ROOT / ".agents/skills/3d-assets"


@pytest.fixture
def node():
    found = shutil.which("node")
    if not found:
        pytest.skip("Node.js is optional")
    return found


@pytest.fixture
def kit(tmp_path, node):
    """Run a script with the kit and the guide's own example; it prints JSON."""
    if not (THREE / "package.json").exists():
        pytest.skip("Three.js is optional; npm --prefix web ci installs it")
    address = {"'three'": THREE / "build/three.module.js", "'three/addons/math/ImprovedNoise.js'": THREE / "examples/jsm/math/ImprovedNoise.js"}
    guide = (SKILL / "references/threejs-games.md").read_text(encoding="utf-8")
    example, = re.findall(r"```js\n(.*?)```", guide, re.DOTALL)
    for name, text in (("three-kit.js", (SKILL / "scripts/three/three-kit.js").read_text(encoding="utf-8")), ("example.mjs", example)):
        for short, path in address.items():
            text = text.replace(f"from {short}", f"from '{path.as_uri()}'")
        (tmp_path / name).write_text(text.replace("./three-kit.js", "./three-kit.mjs"), encoding="utf-8")
    (tmp_path / "three-kit.js").rename(tmp_path / "three-kit.mjs")

    def run(script):
        head = (f"import * as THREE from '{address[chr(39) + 'three' + chr(39)].as_uri()}'\n"
                "import * as kit from './three-kit.mjs'\nimport { wall, fence } from './example.mjs'\n"
                "const stone = new THREE.MeshStandardMaterial(), iron = stone\n")
        (tmp_path / "run.mjs").write_text(head + script, encoding="utf-8")
        done = subprocess.run([node, str(tmp_path / "run.mjs")], capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    return run


def test_example_wall_repeats_fits_and_stays_light(kit):
    result = kit("""
        const facts = params => {
          const g = wall(params, { stone }).geometry, { position, normal, uv, color } = g.attributes
          g.computeBoundingBox()
          return { triangles: g.index.count / 3, box: [g.boundingBox.min.toArray(), g.boundingBox.max.toArray()],
            finite: [position, normal, uv, color].every(a => a.array.every(Number.isFinite)),
            colours: [Math.min(...color.array), Math.max(...color.array)], sum: position.array.reduce((a, b) => a + Math.abs(b), 0) }
        }
        console.log(JSON.stringify([{}, {}, { seed: 0 }, { seed: -3 }, { length: 3.5, seed: 7 }, { length: .2 }].map(facts)))
    """)
    first, again, zero, negative, long, tiny = result
    assert first == again and len({first["sum"], zero["sum"], negative["sum"]}) == 3
    for item in result:
        assert item["finite"] and item["colours"][0] >= 0 and item["colours"][1] <= 1
        assert -.02 < item["box"][0][1] <= .01, "It stands on the floor"
    assert first["triangles"] < 6000 and long["triangles"] < 9500
    assert first["box"][1][0] == pytest.approx(2, abs=.03) and long["box"][1][0] == pytest.approx(3.5, abs=.03)
    assert tiny["triangles"] > 100


def test_no_light_falls_through_the_wall(kit):
    holes = kit("""
        const mesh = wall({ length: 2, seed: 5 }, { stone }), ray = new THREE.Raycaster(), holes = []
        mesh.updateMatrixWorld()
        for (const side of [1, -1]) for (let x = .05; x < 1.96; x += .03) for (let y = .03; y < .7; y += .03) {
          ray.set(new THREE.Vector3(x, y, side * 3), new THREE.Vector3(0, 0, -side))
          const hit = ray.intersectObject(mesh)[0]
          if (!hit || hit.distance > 2.9) holes.push([side, x, y])
        }
        console.log(JSON.stringify(holes))
    """)
    assert holes == []


def test_fence_follows_its_length_and_bad_numbers_are_refused(kit):
    counts, refused = kit("""
        const parts = length => fence({ length }, { iron }).geometry.userData.parts.length
        const attempts = [() => kit.block([0, 1, 1]), () => kit.wornBlocks([kit.block([1, 1, 1])], { metres: 0 }), () => kit.joined([]), () => kit.widths(NaN, 1, 2, kit.random(1))]
        console.log(JSON.stringify([[1, 2, 4].map(parts), attempts.map(run => { try { run(); return false } catch (error) { return error instanceof RangeError } })]))
    """)
    assert counts[0] < counts[1] < counts[2] and all(refused)


@pytest.mark.parametrize("change,message", [
    ({"pieces": [{"name": "wall", "module": "../outside.js"}]}, "inside the project"),
    ({"pieces": [{"name": "wall", "module": "missing.js"}]}, "Not a file"),
    ({"pieces": [{"name": "wall", "module": "in.js", "glb": "a.glb"}]}, "either glb or module"),
    ({"pieces": [{"name": "a b", "module": "in.js"}]}, "a name of its own"),
    ({"pieces": [{"name": "wall", "module": "in.js"}] * 2}, "a name of its own"),
    ({"camera": {}}, "Unknown in the spec: camera"),
    ({"materials": {"stone": {"files": {"map": "no.jpg"}}}}, "Not a file"),
])
def test_stage_refuses_a_wrong_spec_before_starting_a_browser(tmp_path, node, change, message):
    project = tmp_path / "game"
    project.mkdir()
    (project / "in.js").write_text("", encoding="utf-8")
    (tmp_path / "outside.js").write_text("", encoding="utf-8")
    (project / "spec.json").write_text(json.dumps({"pieces": [{"name": "wall", "module": "in.js"}]} | change), encoding="utf-8")
    done = subprocess.run([node, str(SKILL / "scripts/three/stage.mjs"), str(project / "spec.json"), str(tmp_path / "out"), "no-browser", str(THREE)],
                          capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
    assert done.returncode and message in done.stderr and not (tmp_path / "out").exists()


def test_browser_is_named_or_found_but_never_installed(tmp_path, monkeypatch):
    monkeypatch.delenv("ASSET_AUTO_BROWSER", raising=False)
    monkeypatch.setattr(settings, "installed_browser", lambda: None)
    with pytest.raises(FileNotFoundError, match="No Chrome"):
        settings.executable(tmp_path, "browser")
    chosen = tmp_path / "chrome"
    chosen.write_text("", encoding="utf-8")
    monkeypatch.setenv("ASSET_AUTO_BROWSER", str(chosen))
    assert settings.executable(tmp_path, "browser") == str(chosen.resolve())
