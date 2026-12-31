"""Optional loop for scripted models: build or refine one, compare it with the reference, judge, repeat.

Run with the shared runtime's Python (it imports asset_auto):
    direct.py start DIR --height METRES [--reference IMAGE] [--rounds 6|N|unlimited] [--criterion TEXT ...]
                    [--all-rounds] [--triangles N] [--hours H] [--shape-rounds N]
                    [--author blender|three] [--base GLB]    (refine in Blender)
    direct.py grid DIR                    (the reference under a pixel grid, to read coordinates from)
    direct.py camera DIR POINTS.json
    direct.py round DIR
    direct.py judge DIR rNN --review ANSWER.json                          (someone who did not build it)
    direct.py judge DIR rNN --note TEXT [--met NUMBER ...] [--no-gain] [--enough]    (the builder, if nobody else can)
    direct.py status DIR
    direct.py finish DIR rNN
See ../../references/direct-modelling.md for the workflow and limits.
"""

import argparse
import json
import math
import operator
import os
import re
import shutil
import struct
import subprocess
import time
from datetime import datetime
from pathlib import Path

from asset_auto.resources import apply_process_resources
from asset_auto.runtime_execution import run
from asset_auto.settings import executable

HERE = Path(__file__).resolve().parent
DEFAULT_ROUNDS = 6
STALL = 3  # Rounds in a row without a visible gain before the advice changes.
STOP = 6  # The same, before an unlimited run ends.
SECONDS = 1800  # Per process.
SCRIPTS = {"blender": "build.py", "three": "build.mjs"}
EXPORTER = "three_export.mjs"
INPUTS = ("params.json", "views.json")
KIT = "direct_kit.py"  # Copied beside Blender builds.
SIZES = ("width", "depth", "height")  # Along X, Y and Z.
NAMED = ("triangles", "open_edges", "non_manifold_edges", "components", "landmark_px")
METRICS = (*NAMED, *SIZES, "lowest_z", "materials", "images", "image_px")
MEASURED = re.compile(r"\s*(\w+)\s*(?::\s*([^<>=]+?))?\s*(<=|>=|<|>|=)\s*(-?[\d,]*\.?\d+)\s*")
COMPARE = {"<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt, "=": operator.eq}


def runtime_root():
    return Path(os.environ.get("ASSET_AUTO_ROOT") or HERE.parents[4]).resolve()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def rounds_option(text):
    if str(text).lower() == "unlimited":
        return "unlimited"
    if not str(text).isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("use a whole number from 1, or unlimited")
    return int(text)


def measure(text):
    """Metric, part, comparison and number of a criterion the tool decides itself; None when it needs eyes."""
    found = MEASURED.fullmatch(text)
    if found and found[1] in METRICS and (not found[2] or found[1] in NAMED):
        return found[1], found[2], found[3], float(found[4].replace(",", ""))
    if found or re.match(rf"\s*({'|'.join(METRICS)})\s*[:<>=]", text):
        raise SystemExit(f"Cannot measure {text!r}. Write METRIC <=, >=, <, > or = NUMBER with one of "
                         f"{', '.join(METRICS)}; {', '.join(NAMED)} also take :NAME.")
    return None


def value(report, metric, name):
    """The measured number, or None when the round does not provide it."""
    if metric == "landmark_px":
        marks = report.get("landmarks", {})
        found = [mark.get("px_off") for key, mark in marks.items() if name in (None, key)]
        return None if not found or None in found else max(found)
    if name:
        return report["parts"].get(name, {}).get(metric)
    if metric in SIZES:
        return report["size_m"][SIZES.index(metric)]
    if metric == "images":
        return len(report["images"])
    if metric == "image_px":
        return max((max(image[1:]) for image in report["images"]), default=0)
    return report.get(metric)  # Older checks lack some topology measurements.


def offset(mark):
    """One landmark in words, so that nobody has to remember the signs."""
    if "problem" in mark:
        return mark["problem"]
    x, y = mark["px"]
    return (f"{mark['px_off']} px off: {abs(x)} too far {'right' if x > 0 else 'left'}, {abs(y)} too "
            f"{'low' if y > 0 else 'high'} (about {abs(x) * mark['mm_per_px']:.0f} and {abs(y) * mark['mm_per_px']:.0f} mm)")


def marks(data, seen):
    """Offsets of the points a judge read off the pictures of the round: + is too far right or too low."""
    eye, found = data["camera"], {}
    away = math.dist(eye["location"], (0, 0, data["height"] / 2))
    scale = 2 * math.tan(math.radians(eye["fov"] / 2)) * away / data["size"][0] * 1000
    for name, spot in data["landmarks"].items():
        at = seen[name]
        if at is None:
            found[name] = {"problem": "not visible in the picture"}
            continue
        off = [round(at[i] - spot[i], 1) for i in (0, 1)]
        found[name] = {"at_px": at, "px": off, "px_off": round(math.hypot(*off), 1), "mm_per_px": round(scale, 3)}
    return found


def meets(text, report):
    metric, name, compare, number = measure(text)
    found = value(report, metric, name)
    return found is not None and COMPARE[compare](found, number)


def checked(data):
    author = data.setdefault("author", "blender")  # Runs started before the Three.js option.
    if not isinstance(author, str) or author not in SCRIPTS:
        raise SystemExit("direct.json author must be blender or three.")
    if author == "three" and data["base"]:
        raise SystemExit("--base refinement needs Blender. Three.js authors new models only.")
    try:
        data["rounds"] = rounds_option(data["rounds"])
    except argparse.ArgumentTypeError as error:
        raise SystemExit(f"direct.json rounds: {error}") from error
    pictures = [text for text in data["criteria"] if not measure(text)]
    if data["rounds"] == "unlimited" and not pictures:
        raise SystemExit("Unlimited rounds need at least one criterion that is judged from the pictures and says "
                         "when to stop.")
    data["all_rounds"] = bool(data.get("all_rounds"))
    if data["all_rounds"] and data["rounds"] == "unlimited":
        raise SystemExit("all_rounds needs a number of rounds.")
    if data["hours"] is not None and not data["hours"] > 0:
        raise SystemExit("hours must be positive.")
    if data["landmarks"] and not data["reference"]:
        raise SystemExit("landmarks need a reference image.")
    return data


def config(folder):
    """The options stay in direct.json, so a changed request is one edit there."""
    path = folder / "direct.json"
    if not path.is_file():
        raise SystemExit(f"No direct.json in {folder}; run direct.py start first.")
    data = checked(read(path))
    previous = folders(folder, "r")
    if previous:
        author = "three" if (previous[0] / "build.mjs").is_file() else "blender"
        if author != data["author"]:
            raise SystemExit(f"These rounds use {author}. Start a new folder to change author.")
    return data


def image_size(path):
    """Width and height from the file header; the app environment has no image library."""
    data = Path(path).read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return list(struct.unpack(">II", data[16:24]))
    if data[:2] == b"\xff\xd8":
        at = 2
        while at + 9 < len(data) and data[at] == 0xFF:
            marker, length = data[at + 1], struct.unpack(">H", data[at + 2:at + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[at + 5:at + 9])
                return [width, height]
            at += 2 + length
    raise SystemExit("The reference must be a PNG or JPEG file.")


def three_tools(root):
    """Check only the optional authoring environment. No viewer build or automatic install."""
    node = shutil.which("node")
    probe = "parseInt(process.versions.node) >= 22 && typeof require('node:zlib').crc32 === 'function'"
    try:
        ready = node and subprocess.check_output([node, "-p", probe], text=True, timeout=15).strip() == "true"
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Cannot check Node.js for Three.js authoring: {error}") from error
    if not ready:
        raise SystemExit("Three.js authoring needs Node.js 22 or newer with zlib.crc32 on PATH.")
    web = root / "web"
    package = web / "node_modules/three"
    lock = web / "package-lock.json"
    try:
        version = read(lock)["packages"]["node_modules/three"]["version"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Cannot read the locked Three.js version. Check {lock}.") from error
    try:
        installed = read(package / "package.json")["version"]
    except (OSError, ValueError, KeyError, TypeError):
        installed = None
    required = ("build/three.module.js", "build/three.core.js", "examples/jsm/exporters/GLTFExporter.js")
    if installed != version or not all((package / path).is_file() for path in required):
        raise SystemExit(f"Three.js authoring needs three@{version}. Run npm --prefix web ci at the runtime root.")
    return node, version


def start(folder, args):
    if (folder / "direct.json").exists():
        raise SystemExit(f"{folder} already has a direct.json; edit it to change options, or use a new folder.")
    if args.base and not (args.base.is_file() and args.base.suffix.lower() == ".glb"):
        raise SystemExit("--base must be an existing GLB file.")
    size, name = [1024, 1024], None
    if args.reference:
        size = image_size(args.reference)
        name = "reference" + args.reference.suffix.lower()
    # Short runs cannot spare two rounds for the form alone.
    few = args.rounds if args.rounds != "unlimited" else 99
    shape = args.shape_rounds if args.shape_rounds is not None else 2 if few >= 5 else 1 if few >= 3 else 0
    if args.base:
        shape = 0  # Its surface is there from the start.
    data = checked({
        "author": args.author, "reference": name, "size": size, "height": args.height, "rounds": args.rounds,
        "all_rounds": args.all_rounds, "hours": args.hours,
        "started": datetime.now().astimezone().isoformat(timespec="seconds"), "shape_rounds": shape,
        "criteria": [*args.criterion, *([f"triangles <= {args.triangles}"] if args.triangles else [])],
        "camera": view(args.height, (35, 8, 4 * args.height, 28, 0, 0)), "camera_fitted": False,
        "crops": {}, "landmarks": {}, "moving": None,
        "base": str(args.base.resolve()) if args.base else None})
    if args.author == "three":
        _, data["three_version"] = three_tools(runtime_root())
    folder.mkdir(parents=True, exist_ok=True)
    if name:
        shutil.copy2(args.reference, folder / name)
    if args.base:
        shutil.copy2(args.base, folder / "base.glb")
    write(folder / "direct.json", data)
    if not (folder / "params.json").exists():
        write(folder / "params.json", {"height": args.height, "seed": 1})
    print(f"Created {folder / 'direct.json'}. " + (f"Write {SCRIPTS[args.author]}. " if not args.base else "")
          + ("Fit the camera with direct.py camera. " if name else "")
          + ("The first call of round shows the unchanged model as r00." if args.base else ""))
    for number, text in enumerate(data["criteria"], 1):
        print(f"{number}. {text}  [{'measured' if measure(text) else 'judged from the pictures'}]")


def view(height, values):
    """Camera aimed at the middle of the model; azimuth 0 is the -Y front and 90 the +X side."""
    azimuth, elevation, distance, fov, shift_x, shift_y = values
    a, e = math.radians(azimuth), math.radians(elevation)
    return {"location": [round(v, 5) for v in (distance * math.sin(a) * math.cos(e),
                                               -distance * math.cos(a) * math.cos(e),
                                               height / 2 + distance * math.sin(e))],
            "pitch": round(elevation, 4), "yaw": round(azimuth, 4), "fov": round(fov, 4),
            "shift": [round(shift_x, 5), round(shift_y, 5)]}


def project(camera, size, point):
    """Pixel of a 3D point, as Blender renders it with a horizontal sensor fit."""
    yaw, pitch = math.radians(camera["yaw"]), math.radians(camera["pitch"])
    right = (math.cos(yaw), math.sin(yaw), 0)
    ahead = (-math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), -math.sin(pitch))
    up = (-math.sin(yaw) * math.sin(pitch), math.cos(yaw) * math.sin(pitch), math.cos(pitch))
    offset = [p - c for p, c in zip(point, camera["location"], strict=True)]
    x, y, depth = (sum(o * v for o, v in zip(offset, axis, strict=True)) for axis in (right, up, ahead))
    if depth <= 1e-6:
        return None
    scale = 2 * math.tan(math.radians(camera["fov"] / 2)) * depth
    return (size[0] * (.5 - camera["shift"][0] + x / scale),
            size[1] / 2 - size[0] * (y / scale - camera["shift"][1]))


def solve(matrix, vector):
    """Gaussian elimination with pivoting; the systems here are 6 by 6."""
    rows = [[*row, value] for row, value in zip(matrix, vector, strict=True)]
    count = len(rows)
    for i in range(count):
        best = max(range(i, count), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        for r in range(i + 1, count):
            factor = rows[r][i] / rows[i][i]
            rows[r] = [a - factor * b for a, b in zip(rows[r], rows[i], strict=True)]
    result = [0.0] * count
    for i in reversed(range(count)):
        result[i] = (rows[i][-1] - sum(rows[i][c] * result[c] for c in range(i + 1, count))) / rows[i][i]
    return result


def fit(points, size, height):
    """Least-squares camera from 3D points and their pixels, tried from eight sides."""
    def camera(p):
        return view(height, (p[0], p[1], math.exp(p[2]) * height, math.exp(p[3]), p[4], p[5]))

    def errors(p):
        if not -5 < p[2] < 7 or not 0 < p[3] < 4.7 or abs(p[1]) > 89:
            return None
        found = []
        for point in points:
            pixel = project(camera(p), size, point["at"])
            if pixel is None:
                return None
            found += [(pixel[i] - point["pixel"][i]) / size[0] for i in (0, 1)]
        # Few points cannot separate distance, lens and shift; prefer an ordinary lens and no shift.
        return [*found, .002 * (p[3] - math.log(28)), .005 * p[4], .005 * p[5]]

    best = None
    for azimuth in range(-180, 180, 45):
        p, damping = [azimuth, 8.0, math.log(4), math.log(28), 0.0, 0.0], 1e-3
        e = errors(p)
        for _ in range(200):
            if e is None:
                break
            steps = (1e-3, 1e-3, 1e-5, 1e-5, 1e-5, 1e-5)
            columns = []
            for i, step in enumerate(steps):
                moved = errors([v + step * (i == j) for j, v in enumerate(p)])
                columns.append([(b - a) / step for a, b in zip(e, moved or e, strict=True)])
            normal = [[sum(a * b for a, b in zip(ci, cj, strict=True)) for cj in columns] for ci in columns]
            slope = [-sum(a * b for a, b in zip(c, e, strict=True)) for c in columns]
            for i in range(6):
                normal[i][i] = normal[i][i] * (1 + damping) + 1e-15
            change = solve(normal, slope)
            tried = [a + b for a, b in zip(p, change, strict=True)]
            new = errors(tried)
            if new is not None and sum(v * v for v in new) < sum(v * v for v in e):
                gain = sum(v * v for v in e) - sum(v * v for v in new)
                p, e, damping = tried, new, max(damping / 5, 1e-9)
                if gain < 1e-14:
                    break
            else:
                damping *= 5
                if damping > 1e9:
                    break
        if e is not None and (best is None or sum(v * v for v in e) < best[0]):
            best = (sum(v * v for v in e), p)
    if best is None:
        raise SystemExit("No camera fits these points; check their coordinates and pixels.")
    result = camera(best[1])
    result["yaw"] = round((result["yaw"] + 180) % 360 - 180, 4)
    return result


def camera(folder, args):
    data, points = config(folder), read(args.points)
    if not data["reference"]:
        raise SystemExit("There is no reference image to match.")
    if len(points) < 6:
        raise SystemExit("Give at least 6 points, spread over height, width and depth.")
    data["camera"] = fit(points, data["size"], data["height"])
    data["camera_fitted"] = True
    write(folder / "direct.json", data)
    print(json.dumps(data["camera"]))
    for point in points:
        pixel = project(data["camera"], data["size"], point["at"])
        off = math.dist(pixel, point["pixel"])
        print(f"{off:6.1f} px off  {point.get('name', point['at'])}")


def grid(root, folder):
    if not config(folder)["reference"]:
        raise SystemExit("There is no reference image.")
    blender(root, HERE / "pictures.py", [folder], folder / "grid.log")
    print("\n".join(str(path) for path in sorted(folder.glob("grid_*.png"))))


def folders(folder, letter):
    return sorted((p for p in folder.glob(f"{letter}[0-9][0-9]*") if p.is_dir() and p.name[1:].isdigit()),
                  key=lambda p: int(p.name[1:]))


def state(folder, data):
    """What the recorded judgements say about the next step."""
    done, criteria, seen = folders(folder, "r"), data["criteria"], {}
    for path in done:
        if (path / "judge.json").is_file():
            verdict = read(path / "judge.json")
            report = {**read(path / "check.json"), "landmarks": verdict.get("landmarks", {})}
            seen[path.name] = {
                "met": [text for text in criteria
                        if (meets(text, report) if measure(text) else text in verdict["met"])],
                "shape_only": report["shape"], **{k: verdict[k] for k in ("gain", "by", "note")},
                "enough": bool(verdict.get("enough")), "faults": verdict.get("faults"),
                "landmarks": {name: offset(mark) for name, mark in report["landmarks"].items()}}
    # A gain means visibly better than the best before it, so the last gain is the best round.
    best = next((name for name in reversed(seen) if seen[name]["gain"]), None)
    stalled = len(seen) - 1 - list(seen).index(best) if best else 0
    # Numbers alone say nothing about the likeness, so without a criterion for the eyes the judge also says whether a
    # fault is left. A shape round is unfinished on purpose.
    by_eye, enough = not all(measure(text) for text in criteria), "every criterion is met"
    if not by_eye:
        enough = "no visible fault is left" + (" and every number is met" if criteria else "")
    complete = [name for name, s in seen.items() if len(s["met"]) == len(criteria) and not s["shape_only"]
                and name != "r00" and (by_eye or s["enough"])]
    best = complete[-1] if complete else best
    unmet = [text for text in criteria if not best or text not in seen[best]["met"]]
    unlimited, hours, stopped = data["rounds"] == "unlimited", data["hours"], None
    count = sum(path.name != "r00" for path in done)  # r00 is the model to refine, not a round.
    if complete and unlimited:
        stopped = enough
    elif not unlimited and count >= data["rounds"]:
        stopped = "the round limit is reached"
    elif unlimited and stalled >= STOP:
        stopped = f"no visible gain in {STOP} rounds"
    elif hours and time.time() - datetime.fromisoformat(data["started"]).timestamp() > hours * 3600:
        stopped = f"the time limit of {hours:g} hours is reached"
    if data["base"] and not done:
        step = "round: it shows the unchanged model as r00"
    elif done and done[-1].name not in seen:
        step = (f"judge {done[-1].name}: give {done[-1] / 'review.md'} to someone who did not build it"
                + ("" if unlimited else "; only if nobody can, open its pictures yourself"))
    elif stopped or (complete and not data["all_rounds"]):
        step = ((f"finish {best}: " if best else "report that no round was finished: ")
                + (enough if complete else stopped) + ("; name what is unmet" if unmet else ""))
    elif stalled >= STALL:
        step = f"round {count + 1}, but no visible gain in {stalled} rounds: rebuild the weakest part in a different way"
    else:
        step = (f"round {count + 1}" + (" (no limit)" if unlimited else f" of {data['rounds']}")
                + (", shape only: no textures and no fur yet" if count < data["shape_rounds"] else ""))
    return {"rounds_done": count, "rounds": data["rounds"], "failed_builds": len(folders(folder, "f")),
            "judged": seen, "best": best, "unmet": unmet, "stopped": stopped, "next": step}


def asks_enough(data, report, target):
    """Whether the judge also decides if this round can be the last: not for a shape round, nor when criteria do."""
    return not (report["shape"] or target.name == "r00" or data["all_rounds"]
                or any(not measure(text) for text in data["criteria"]))


def review(target, data, report, earlier):
    """The request for a judge who sees the pictures and the criteria, but neither the script nor its history."""
    asked = {i: text for i, text in enumerate(data["criteria"], 1) if not measure(text)}
    goal = "reference" if data["reference"] else "goal"
    lines = ["# Judge one round of a 3D model", "",
             ("You did not build this model. Decide only from the pictures named here and change nothing. Do not open "
             "other files: the script and earlier verdicts would influence you."), "",
             f"Folder: {target}", ""]
    lines += [f"- `{name}`: {text}" for name, text in report["pictures"].items()]
    if report["shape"]:
        lines += ["", ("This is a shape round: colour, texture and fur are missing on purpose. Judge form and "
                  "proportion. A criterion that needs colour or surface is not met yet.")]
    if target.name == "r00":
        lines += ["", "This is a finished model before any change. Look for its weakest parts: broken, missing, blurred, faceted."]
    lines += ["", "## Criteria", ""]
    lines += [f"{i}. {text}" for i, text in asked.items()] or ["None; answer `criteria` with `{}`."]
    lines += ["", "A criterion is met only when the pictures clearly show it. Doubtful or not visible means not met.",
              "", "## Progress", "",
              f"`gain`: is this round, as a whole, visibly closer to the {goal} "
              f"than round {earlier}? Compare the two side by side. A mere difference is not a gain, and neither is a round "
              "that improves one thing and spoils another of equal weight." if earlier else
              "`gain`: true, because there is no earlier round."]
    enough = asks_enough(data, report, target)
    if enough:
        lines += ["", "## Good enough to stop?", "",
                  (f"Every model differs from its {goal} somewhere, and another round would always find something. Look at "
                   "`compare.png` at its normal size and at `around.png`, and sort what you see:"), "",
                  ("- `faults`: what is wrong for any viewer: broken, torn, floating, missing, smeared, blocky, a part that looks "
                   "unfinished or stuck on, a face or shape that makes it a different character or object. The worst first."),
                  ("- `differences`: everything else, such as a slightly different expression, tone, texture grain, fold or edge, "
                   "and all that shows only when enlarged or searched for."), "",
                  ("`enough`: true if `faults` is empty and the main subject (the face of a character, the most prominent part of "
                   f"an object) looks finished and like the {goal}. Otherwise false.")]
    points = data["landmarks"]
    if points:
        lines += ["", "## Points", "",
                  ("In every `landmarks_` picture the left half is the reference with green numbered crosses and the right "
                   "half is this round under a cyan grid whose numbers are pixels, x to the right and y down. For each "
                   "point find that feature in the right half and read its position between the grid lines, to about two "
                   "pixels. Report where the feature is, not where the cross would put it; `null` if you cannot see it."),
                  "", *(f"{i}. {name}" for i, name in enumerate(points, 1))]
    lines += ["", "## Answer", "", "Only this JSON:", "", "```json",
              json.dumps({"judge": "your model or name",
                          "criteria": {str(i): {"met": False, "why": "what the picture shows"} for i in asked},
                          "gain": True, **({"faults": [], "differences": [], "enough": False} if enough else {}),
                          "note": "the one to three largest remaining differences and where they are; then what got "
                                                "worse, if anything",
                          **({"landmarks": {name: [0, 0] for name in points}} if points else {})},
                         indent=1, ensure_ascii=False), "```", ""]
    (target / "review.md").write_text("\n".join(lines), encoding="utf-8")


def tail(path, lines):
    if not path.is_file():
        return ""
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def blender(root, script, arguments, log, timeout=SECONDS):
    run(root, "blender", [executable(root, "blender"), "--background", "--factory-startup", "--python-exit-code",
                          "1", "--python", str(script), "--", *map(str, arguments)], log=log, timeout=timeout)


def build_round(root, folder):
    data = config(folder)
    done, now = folders(folder, "r"), state(folder, data)
    if done and done[-1].name not in now["judged"]:
        raise SystemExit(f"{done[-1].name} has no verdict yet. Next: {now['next']}")
    if now["stopped"]:
        raise SystemExit(f"No more rounds: {now['stopped']}. Next: {now['next']}. Change rounds or hours in "
                         "direct.json only when the user asks for more.")
    unchanged = bool(data["base"]) and not done
    script = SCRIPTS[data["author"]]
    if not unchanged and not (folder / script).is_file():
        raise SystemExit(f"Missing {folder / script}")
    if data["author"] == "three":
        node, version = three_tools(root)
        if "three_version" not in data:
            raise SystemExit("Missing three_version. Start a new folder with --author three.")
        if version != data["three_version"]:
            raise SystemExit(f"This run uses three@{data['three_version']}. Restore it or start a new work folder.")
    here = folder / "building"
    shutil.rmtree(here, ignore_errors=True)
    here.mkdir()
    for name in (script, *INPUTS):
        if (folder / name).is_file():
            shutil.copy2(folder / name, here / name)
    helper = EXPORTER if data["author"] == "three" else KIT
    shutil.copy2(HERE / helper, here / helper)
    stage, best = "build", now["best"]
    flags = ["quick", *(["shape"] if now["rounds_done"] < data["shape_rounds"] else []),
             *([f"earlier={best}"] if best else [])]
    try:
        read(here / "params.json")
        base = [folder / "base.glb"] if data["base"] else []
        if unchanged:
            shutil.copy2(base[0], here / "asset.glb")
        elif data["author"] == "three":
            # Use the host CPU policy. Only the subsequent Blender check takes a Blender slot.
            run(root, None, [node, str(here / EXPORTER), str(root)], log=here / "build.log", timeout=SECONDS)
        else:
            blender(root, here / "build.py", [here / "params.json", here, *base], here / "build.log")
            shutil.rmtree(here / "__pycache__", ignore_errors=True)
        if not (here / "asset.glb").is_file():
            raise RuntimeError(f"{script} ended without writing asset.glb")
        stage = "check"
        blender(root, HERE / "check.py", [folder, here, *flags], here / "check.log")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        target = folder / f"f{len(folders(folder, 'f')) + 1:02d}"
        here.rename(target)
        message = str(error)
        if data["author"] == "three" and stage == "build":
            message = message.replace("None process failed", "Node.js process failed", 1)
        raise SystemExit(f"FAILED {target} ({stage}); it does not count as a round.\n{message[:500]}\n"
                         + tail(target / f"{stage}.log", 40)) from error
    target = folder / ("r00" if unchanged else f"r{now['rounds_done'] + 1:02d}")
    here.rename(target)
    report = read(target / "check.json")
    review(target, data, report, best)
    criteria = {}
    for number, text in enumerate(data["criteria"], 1):
        asked = measure(text)
        criteria[number] = text + ("  [judge from the pictures]" if not asked else
                                   "  [measured from the points in the review]" if asked[0] == "landmark_px" else
                                   f"  [measured {value(report, *asked[:2])}: {'met' if meets(text, report) else 'NOT met'}]")
    largest = max((max(image[1:]) for image in report["images"]), default=0)
    print(json.dumps({"round": target.name, "folder": str(target), "was": now["next"],
                      **{k: report[k] for k in ("lowest_z", "triangles", "open_edges", "components",
                                                "non_manifold_edges", "pictures") if k in report},
                      "size_m": " x ".join(map(str, report["size_m"])),
                      "images": f"{len(report['images'])}, largest {largest} px",
                      **{k: report[k] for k in ("moving_error", "view_errors") if k in report},
                      "camera_fitted": data["camera_fitted"], "criteria": criteria,
                      "next": state(folder, data)["next"]}, indent=1, ensure_ascii=False))
    print("\n".join(line for line in tail(target / "build.log", 400).splitlines() if line.startswith("LOG")))


def judge(folder, args):
    data, target = config(folder), folder / args.round
    if not (target / "check.json").is_file():
        raise SystemExit(f"{target} is not a finished round.")
    asked = {i: text for i, text in enumerate(data["criteria"], 1) if not measure(text)}
    asks = asks_enough(data, read(target / "check.json"), target)
    if args.review:
        answer = read(args.review)
        try:
            by, gain, note = answer["judge"], answer["gain"], answer["note"]
            enough, faults = (answer["enough"], answer["faults"]) if asks else (False, None)
            verdicts = {i: answer["criteria"][str(i)]["met"] for i in asked}
            points = {name: answer["landmarks"][name] for name in data["landmarks"]}
        except (KeyError, TypeError) as error:
            raise SystemExit(f"The review lacks {error}; ask the judge for the JSON that review.md shows.") from error
        if not all(isinstance(v, bool) for v in (gain, *verdicts.values())) or not (by and note):
            raise SystemExit("The review needs true or false for gain and every criterion, a judge and a note.")
        if asks and not (isinstance(enough, bool) and isinstance(faults, list) and not (enough and faults)):
            raise SystemExit("The review needs a list of faults, and true or false for enough, which is true only without a fault.")
        if not all(at is None or (isinstance(at, list) and [type(v) in (int, float) for v in at] == [True, True])
                   for at in points.values()):
            raise SystemExit("The review needs [x, y] in pixels, or null, for every landmark.")
        met = [i for i, yes in verdicts.items() if yes]
    elif data["rounds"] == "unlimited":
        raise SystemExit(f"Unlimited rounds are judged by someone who did not build the model: give them {target / 'review.md'} "
                         "and pass the answer with --review. If nobody can, tell the user and set a number of rounds.")
    else:
        if not args.note:
            raise SystemExit("Give --note with the largest remaining differences, or --review.")
        if any(number not in asked for number in args.met):
            raise SystemExit(f"--met takes the numbers of criteria judged from the pictures: {sorted(asked)}. "
                             "The others are measured.")
        by, gain, note, met, answer, points = "builder", not args.no_gain, args.note, args.met, None, {}
        if args.enough and not asks:
            raise SystemExit("--enough does not count here: this is a shape round or the unchanged model, all rounds are "
                             "wanted, or criteria decide.")
        enough, faults = args.enough, None
    first = target == folders(folder, "r")[0]
    write(target / "judge.json", {"by": by, "met": [asked[i] for i in sorted(set(met))], "gain": gain or first,
                                  "enough": enough, "faults": faults, "note": note, "landmarks": marks(data, points) if points else {},
                                  **({"review": answer} if answer else {})})
    print(json.dumps(state(folder, data), indent=2, ensure_ascii=False))


def finish(root, folder, args):
    data, source, target = config(folder), folder / args.round, folder / "final"
    if not (source / "judge.json").is_file():
        raise SystemExit(f"{args.round} has not been judged.")
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir()
    for name in (*INPUTS, *SCRIPTS.values(), KIT, EXPORTER, "author.json", "asset.glb", "source.blend", "judge.json"):
        if (source / name).is_file():
            shutil.copy2(source / name, target / name)
    # Full quality took 17 minutes for a gate on a busy computer.
    blender(root, HERE / "check.py", [folder, target], target / "check.log", timeout=2 * SECONDS)
    report, now = read(target / "check.json"), state(folder, data)
    seen = now["judged"][args.round]
    unmet = [text for text in data["criteria"] if text not in seen["met"]]
    author = read(target / "author.json") if (target / "author.json").is_file() else {"author": "blender"}
    write(target / "summary.json", {**author,
        "source_round": args.round, "rounds_done": now["rounds_done"], "rounds": data["rounds"],
        "stopped": now["stopped"], "unmet_criteria": unmet, "judged_by": seen["by"], "shape_only": seen["shape_only"],
        "triangles": report["triangles"], "size_m": report["size_m"]})
    glb, budget, base = str(target / "asset.glb"), max(report["triangles"], 1000), Path(data["base"] or "")
    tool = f"Three.js (three@{author['three_version']})" if author["author"] == "three" else "Blender"
    done = f"{'Refined' if data['base'] else 'Modelled directly'} in {tool} by script, {now['rounds_done']} rounds"
    if (base.parent / "manifest.json").is_file() and base.parent.parent.parent == root / ".assets":
        # A library model gets a new revision with its parent, not a new asset.
        spec = {"blender_edit_spec": {"asset_id": base.parent.parent.name, "revision": base.parent.name,
                                      "script": str(HERE / "adopt.py"), "parameters": {"glb": glb},
                                      "description": done, "triangle_budget": budget}}
    else:
        spec = {"import_spec": {"asset_id": "CHOOSE-AN-ID", "provider": "import", "source": glb, "prompt": done,
                                "triangle_budget": budget}}
    print(json.dumps({"final": str(target), "author": author["author"], "unmet_criteria": unmet, "judged_by": seen["by"],
                      "shape_only": seen["shape_only"], **spec}, indent=2, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text):
        added = commands.add_parser(name, help=text)
        added.add_argument("folder", type=Path)
        return added

    new = command("start", "create the work folder and its options")
    new.add_argument("--author", choices=SCRIPTS, default="blender",
                     help="new models: Blender by default, three only for explicit Three.js authoring")
    new.add_argument("--height", type=float, required=True, help="metres")
    new.add_argument("--reference", type=Path, help="PNG or JPEG")
    new.add_argument("--rounds", type=rounds_option, default=DEFAULT_ROUNDS,
                     help=f"default {DEFAULT_ROUNDS}; a number, or unlimited together with --criterion")
    new.add_argument("--all-rounds", action="store_true", help="use every round even when the model is good enough before")
    new.add_argument("--criterion", action="append", default=[],
                     help="finish condition, repeatable: a sentence to judge from the pictures, or METRIC <= NUMBER")
    new.add_argument("--triangles", type=int, help="short for --criterion 'triangles <= N'")
    new.add_argument("--base", type=Path, help="GLB to refine instead of building from nothing")
    new.add_argument("--hours", type=float, help="start no further round this long after start")
    new.add_argument("--shape-rounds", type=int, help="first rounds without textures and fur; default 2, fewer in short runs")
    command("grid", "draw a pixel grid over the reference and its crops")
    command("camera", "fit the reference camera").add_argument("points", type=Path)
    command("round", "build, render and compare once")
    verdict = command("judge", "record what the pictures of a round show")
    verdict.add_argument("round")
    verdict.add_argument("--review", type=Path, help="JSON answer to the round's review.md; needed in unlimited runs")
    verdict.add_argument("--met", type=int, nargs="*", default=[], help="numbers of the picture criteria this round meets")
    verdict.add_argument("--no-gain", action="store_true", help="not visibly better than the best earlier round")
    verdict.add_argument("--enough", action="store_true", help="no fault is left that any viewer would see")
    verdict.add_argument("--note", help="the largest remaining differences")
    command("status", "show progress and the next step")
    command("finish", "render the chosen round in full and collect its files").add_argument("round")
    args = parser.parse_args(argv)
    if args.command == "start" and args.height <= 0:
        parser.error("--height must be positive")
    if args.command == "judge" and args.review and (args.met or args.note or args.no_gain or args.enough):
        parser.error("--review already holds the verdict; leave out --met, --note, --no-gain and --enough")
    root, folder = runtime_root(), args.folder.resolve()
    if args.command == "start":
        start(folder, args)
    elif args.command == "camera":
        camera(folder, args)
    elif args.command == "judge":
        judge(folder, args)
    elif args.command == "status":
        print(json.dumps(state(folder, config(folder)), indent=2, ensure_ascii=False))
    else:
        apply_process_resources(root)
        if args.command == "grid":
            grid(root, folder)
        elif args.command == "round":
            build_round(root, folder)
        else:
            finish(root, folder, args)


if __name__ == "__main__":
    main()
