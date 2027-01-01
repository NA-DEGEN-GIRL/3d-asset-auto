"""Look at pieces of a Three.js game in Three.js: stage.py SPEC.json OUT

Builds the modules and loads the GLB files named in the spec, puts them into one scene, and writes pictures, the
exported GLB and report.json to OUT. Uses an installed Chrome, Edge or Chromium without a window and without the GPU.
See references/threejs-games.md. Modules are code: read them before running them.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from asset_auto.resources import apply_process_resources
from asset_auto.runtime_execution import run
from asset_auto.settings import executable

HERE = Path(__file__).resolve().parent


def three_package(root, project):
    """The game's own Three.js, so that the pictures show what players get; otherwise the runtime's locked one."""
    for folder in (project, *project.parents):
        if (folder / "node_modules/three/build/three.module.js").is_file():
            return folder / "node_modules/three"
    package = root / "web/node_modules/three"
    if (package / "build/three.module.js").is_file():
        return package
    raise SystemExit("No Three.js found in the project. Install it there, or run npm --prefix web ci at the runtime root.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        raise SystemExit(__doc__)
    root = Path(os.environ.get("ASSET_AUTO_ROOT") or HERE.parents[4]).resolve()
    spec, out = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    given = json.loads(spec.read_text(encoding="utf-8-sig"))
    project = (spec.parent / given.get("project", ".")).resolve()
    node = shutil.which("node")
    if not node or int(subprocess.check_output([node, "-p", "parseInt(process.versions.node)"], text=True, timeout=15)) < 22:
        raise SystemExit("The stage needs Node.js 22 or newer on PATH.")
    try:
        browser = executable(root, "browser")
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error
    apply_process_resources(root)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "stage.log"
    try:
        run(root, None, [node, str(HERE / "stage.mjs"), str(spec), str(out), browser, str(three_package(root, project))],
            log=log, timeout=420)
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else str(error)
        raise SystemExit(text[-6000:]) from error
    print(log.read_text(encoding="utf-8", errors="replace"))


if __name__ == "__main__":
    main()
