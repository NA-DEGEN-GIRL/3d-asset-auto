"""The stage with a real browser: the guide's example, its GLB, relief, and what a GLB cannot carry. No inference, no GPU."""

import json
import os
import re
import struct
import subprocess
import sys
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/3d-assets"


def png(path, size, pixel=None):
    """A picture from a function of x and y, or noise, which no compression makes smaller."""
    rows = b"".join(b"\0" + (bytes(channel for x in range(size) for channel in pixel(x, y)) if pixel else os.urandom(size * 3)) for y in range(size))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def stage(project, name, spec):
    (project / f"{name}.json").write_text(json.dumps(spec), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SKILL / "scripts/three/stage.py"), str(project / f"{name}.json"), str(project / name)],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=500, check=False)
    return done, json.loads((project / name / "report.json").read_text(encoding="utf-8"))


def main():
    project = ROOT / ".work" / f"smoke-three-{uuid.uuid4().hex[:8]}"
    (project / "src").mkdir(parents=True)
    example, = re.findall(r"```js\n(.*?)```", (SKILL / "references/threejs-games.md").read_text(encoding="utf-8"), re.DOTALL)
    (project / "src/props.js").write_text(example, encoding="utf-8")
    (project / "src/bad.js").write_text("""
        import { BoxGeometry, Mesh, ShaderMaterial } from 'three'
        export const glow = () => new Mesh(new BoxGeometry(), new ShaderMaterial({ name: 'glow' }))
        export const heavy = (_, { noise }) => new Mesh(new BoxGeometry(), noise)
        export const broken = () => { throw new Error('no such stone') }
    """, encoding="utf-8")
    png(project / "grain.png", 128, lambda x, y: [150 + (x * 7 + y * 13) % 60] * 3)
    # Bumps of 16 pixels, lit from one side: turned over, they would look like dents.
    png(project / "bumps.png", 128, lambda x, y: [int(127 + 90 * ((x % 16) / 8 - 1)), int(127 - 90 * ((y % 16) / 8 - 1)), 200])
    stone = {"vertexColors": True, "files": {"map": "grain.png", "normalMap": "bumps.png"}}
    pieces = [{"name": "wall", "module": "src/props.js", "places": [[0, 0, 0]]},
              {"name": "wall_long", "module": "src/props.js", "export": "wall", "params": {"length": 3, "seed": 0}, "places": [[2, 0, 0]]},
              {"name": "fence", "module": "src/props.js", "places": [[0, 0, 1.5], [2, 0, 1.5]]}]
    materials = {"stone": stone, "iron": {"metalness": .6, "vertexColors": True}}
    done, report = stage(project, "good", {"materials": materials, "pieces": pieces, "glb": "set",
                                           "views": {"near": {"at": [2, 1.2, 4], "look": [2, .5, 0]}}})
    assert done.returncode == 0 and report["errors"] == [], report["errors"]
    assert report["views"]["near"]["changed_by_glb_percent"] < .2, "The GLB has to look like the module, relief included"
    assert all(report["pieces"][name]["draw_calls"] == 1 for name in ("wall", "wall_long", "fence"))
    assert report["pieces"]["wall_long"]["size_m"][0] > report["pieces"]["wall"]["size_m"][0] + .9
    assert any("fence" in note for note in report["notes"]) and not any(" wall" in note for note in report["notes"])
    assert {"near.png", "piece-wall.png", "piece-fence.png", "set.glb"} <= {path.name for path in (project / "good").iterdir()}
    raw = (project / "good/set.glb").read_bytes()
    document = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    assert {node["name"] for node in document["nodes"]} >= {"wall", "wall_long", "fence"} and len(document["images"]) == 2

    # A file of more than ten megabytes: as part of a message it ended the connection to the browser.
    png(project / "noise.png", 2048)
    done, report = stage(project, "large", {"materials": {"noise": {"files": {"map": "noise.png"}}},
                                            "pieces": [{"name": "heavy", "module": "src/bad.js"}]})
    assert done.returncode == 0 and report["glb"]["heavy.glb"]["bytes"] > 1e7, done.stderr[-500:]

    # A GLB of the first run beside a module, a shader that a GLB cannot carry, and a piece that fails.
    done, report = stage(project, "bad", {"materials": {"stone": {"files": stone["files"]}}, "pieces": [
        {"name": "set", "glb": "good/set.glb", "height": 2}, {"name": "plain", "module": "src/props.js", "export": "wall"},
        {"name": "glow", "module": "src/bad.js", "places": [[0, 0, 3]]}, {"name": "broken", "module": "src/bad.js"}]})
    assert done.returncode and report["pieces"]["set"]["size_m"][1] == 2 and report["pieces"]["set"]["lowest_y"] == 0
    assert any("broken: no such stone" in error for error in report["errors"])
    assert any("does not survive" in text for text in report["pieces"]["glow"]["warnings"])
    assert any("set vertexColors" in text for text in report["pieces"]["plain"]["warnings"])
    print(json.dumps({"passed": True, "sandbox": str(project), "visual_review": "Not asserted by smoke; inspect the pictures separately."}, indent=2))


if __name__ == "__main__":
    main()
