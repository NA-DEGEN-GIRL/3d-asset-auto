"""Optional AnyHair tool: install it, or film a hair mesh as strands blowing in the wind.

Run with the shared runtime's Python (it imports asset_auto):
    hair.py setup
    hair.py wind HAIR.glb --body BODY.glb --out DIR [--preview]
See ../../references/hair.md for settings and limits.
"""

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
from pathlib import Path

from asset_auto.resources import apply_process_resources, blender_threads, child_env
from asset_auto.runtime_execution import run
from asset_auto.settings import executable

HERE = Path(__file__).resolve().parent
LOCK = HERE / "requirements.lock"
VERSION = "1.4.0"
REPOSITORY = "https://github.com/baitouwuya/any-hair.git"
COMMIT = "8edde729fe47e86cb53c173b3b06459c679e54f5"  # Tag v1.4.0
FPS = 24
PREVIEW_STEP = 12
# Degrees around the character, from its front towards its own left.
SIDES = ("front", "front-left", "left", "back-left", "back", "back-right", "right", "front-right")
FACING = {"AUTO": 0, "NEG_Y": 0, "POS_X": 90, "POS_Y": 180, "NEG_X": 270}


def runtime_root():
    return Path(os.environ.get("ASSET_AUTO_ROOT") or HERE.parents[4]).resolve()


def hair_python(root):
    return root / ".runtime" / "anyhair" / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def build_linux_wheel(python, source):
    """Compile the same release; upstream's build script supports Linux but no Linux wheel is published."""
    if not shutil.which("git") or not (shutil.which("clang++") or shutil.which("g++")):
        raise SystemExit("Building AnyHair on Linux needs git and g++ or clang++.")
    source.mkdir(parents=True, exist_ok=True)
    for command in (["init", "-q"], ["config", "remote.origin.url", REPOSITORY],
                    ["sparse-checkout", "set", "--no-cone", "/addon/", "/anyhair/", "/native/", "/build.py",
                     "/LICENSE"],  # The rest of the repository is hundreds of megabytes of media.
                    ["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", COMMIT],
                    ["checkout", "-q", "--force", COMMIT]):
        subprocess.run(["git", "-C", str(source), *command], check=True)
    header = source / "native" / "src" / "precision_internal.hpp"
    header.write_text("#include <climits>  // UINT_MAX; GCC does not provide it through the includes below.\n"
                      + header.read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run([str(python), "build.py", "--with-cli"], cwd=source, check=True)
    return next((source / "dist").glob(f"anyhair-{VERSION}-*.whl"))


def setup(root):
    """Install the hash-pinned release into its own environment; rerunning repairs it."""
    if platform.system() not in ("Windows", "Linux") or platform.machine().upper() not in ("AMD64", "X86_64"):
        raise SystemExit("AnyHair setup here supports Windows and Linux on x64 only.")
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("Install uv first; see INSTALL.md.")
    python = hair_python(root)
    subprocess.run([uv, "venv", "--python", "3.13", "--allow-existing", str(python.parents[1])], check=True)
    subprocess.run([uv, "pip", "sync", "--python", str(python), "--require-hashes", "--only-binary", ":all:",
                    str(LOCK)], check=True)
    if platform.system() == "Linux":
        wheel = build_linux_wheel(python, root / ".runtime" / "anyhair" / "source")
        subprocess.run([uv, "pip", "install", "--python", str(python), "--no-deps", str(wheel)], check=True)
    check = json.loads(subprocess.check_output([str(python), "-m", "anyhair", "doctor", "--json"]))
    if not check["ok"] or not check["native"]["available"] or check["anyhair"] != VERSION:
        raise SystemExit(f"AnyHair installed but its self-check failed: {json.dumps(check)[:600]}")
    record = {"backend": "anyhair", "version": VERSION, "source_commit": COMMIT, "license": "Apache-2.0",
              "python": check["python"], "requirements_sha256": hashlib.sha256(LOCK.read_bytes()).hexdigest()}
    path = root / ".runtime" / "installed" / "anyhair.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    command = python.with_name("anyhair.exe" if os.name == "nt" else "anyhair")
    print(json.dumps({**record, "command": str(command)}, indent=2))


def wind(root, args):
    """Solve strands, collide them with the body, simulate, render and encode."""
    python, ffmpeg = hair_python(root), shutil.which("ffmpeg")
    if not python.is_file():
        raise SystemExit("AnyHair is not installed; run hair.py setup.")
    if not ffmpeg:
        raise SystemExit("ffmpeg is required on PATH to write the video.")
    hair, body, out = args.hair.resolve(), args.body.resolve(), args.out.resolve()
    for path in (hair, body):
        if not path.is_file():
            raise SystemExit(f"Missing input: {path}")
    cache, frames = out / "cache", out / "frames"
    cache.mkdir(parents=True, exist_ok=True)
    blender = executable(root, "blender")
    facing = math.radians(FACING[args.front_axis])
    source = facing + math.radians(45 * SIDES.index(args.wind_from))
    motion = {"at_bone": args.at_bone, "offset": args.offset, "hide": args.hide, "lower_arms": args.lower_arms,
              "front_axis": args.front_axis, "facing": facing, "strength": args.strength, "fps": FPS,
              "blows_towards": [-math.sin(source), math.cos(source)], "seconds": args.seconds}
    look = {"size": args.size, "views": args.views, "samples": args.samples,
            "threads": blender_threads(root) or 0,
            "step": PREVIEW_STEP if args.preview else 1}
    (cache / "shot.json").write_text(json.dumps({**motion, **look}, indent=2), encoding="utf-8")

    def blend(stage):
        run(root, "blender", [blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P",
                              str(HERE / "scene.py"), "--", stage, str(cache), str(body), str(frames)],
            log=cache / f"{stage}.log")

    def strands(stage):
        subprocess.run([str(python), "-X", "utf8", str(HERE / "strands.py"), stage, str(cache), str(hair)],
                       env=child_env(root, "blender"), check=True)

    # The full render reuses a preview's simulation unless something that affects motion changed.
    motion["inputs"] = [[str(path), hashlib.sha256(path.read_bytes()).hexdigest()] for path in (hair, body)]
    marker = cache / "simulated.json"
    if not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")) != motion:
        marker.unlink(missing_ok=True)
        strands("solve")
        blend("prepare")
        strands("simulate")
        marker.write_text(json.dumps(motion), encoding="utf-8")
    shutil.rmtree(frames, ignore_errors=True)
    blend("render")

    streams = []
    for view in args.views:
        streams += ["-framerate", str(FPS), "-i", str(frames / f"{view}_%04d.png")]
    side_by_side = "".join(f"[{index}]" for index in range(len(args.views)))
    side_by_side += f"hstack={len(args.views)}" if len(args.views) > 1 else "null"
    count = len(list(frames.glob(f"{args.views[0]}_*.png")))
    every = max(1, count // 12)
    rows = math.ceil(math.ceil(count / every) / 2)
    sheet = out / "sheet.png"
    subprocess.run([ffmpeg, "-v", "error", "-y", *streams, "-filter_complex",
                    f"{side_by_side},select=not(mod(n\\,{every})),scale=800:-2,tile=2x{rows}",
                    "-frames:v", "1", str(sheet)], check=True)
    result = {"sheet": str(sheet), "frames": count, "preview": args.preview}
    if not args.preview:
        video = out / "wind.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-y", *streams, "-filter_complex",
                        f"{side_by_side},format=yuv420p", "-c:v", "libx264", "-crf", "17",
                        "-movflags", "+faststart", str(video)], check=True)
        result["video"] = str(video)
        # About 12 MB per frame for 42,000 strands; the video is the deliverable.
        marker.unlink()
        shutil.rmtree(cache / "positions")
    print(json.dumps(result, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="install or repair the pinned AnyHair release")
    film = commands.add_parser("wind", help="render strands blowing in the wind to a video")
    film.add_argument("hair", type=Path, help="polygon hair mesh (.glb)")
    film.add_argument("--body", type=Path, required=True, help="character the hair collides with (.glb)")
    film.add_argument("--out", type=Path, required=True)
    film.add_argument("--at-bone", help="the hair mesh is local to this body bone, e.g. head")
    film.add_argument("--offset", type=float, nargs=3, default=[0, 0, 0], metavar=("X", "Y", "Z"),
                      help="extra hair placement, Blender Z-up metres")
    film.add_argument("--front-axis", default="NEG_Y", choices=FACING,
                      help="where the face points in Blender axes; a glTF face towards +Z is NEG_Y")
    film.add_argument("--hide", nargs="*", default=[], help="body object name prefixes to leave out")
    film.add_argument("--lower-arms", nargs=2, metavar=("LEFT", "RIGHT"), help="upper-arm bones of a T-pose")
    film.add_argument("--wind-from", choices=SIDES, default="front-right", help="the character's own side")
    film.add_argument("--strength", type=float, default=1.0)
    film.add_argument("--seconds", type=float, default=8.0)
    film.add_argument("--size", type=int, default=720, help="pixels per view")
    film.add_argument("--views", nargs="+", choices=["front", "back"], default=["front", "back"])
    film.add_argument("--samples", type=int, help="default 64, or 16 when the host policy renders on the CPU")
    film.add_argument("--preview", action="store_true",
                      help=f"render every {PREVIEW_STEP}th frame to a sheet; the full run then reuses the motion")
    args = parser.parse_args(argv)
    root = runtime_root()
    apply_process_resources(root)  # Compiling and simulating also stay within the host's CPU policy.
    setup(root) if args.command == "setup" else wind(root, args)


if __name__ == "__main__":
    main()
