"""Optional direct-modelling loop in the skill folder: options, camera fit, criteria, judging and stopping.

Blender is replaced, so nothing is built or rendered here.
"""

import importlib.util
import json
import math
import struct
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / ".agents/skills/3d-assets/scripts/direct/direct.py"


@pytest.fixture
def direct(monkeypatch):
    spec = importlib.util.spec_from_file_location("direct_tool_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def blender(root, runtime, command, *, log, timeout):
        assert runtime == "blender" and timeout
        script, arguments = Path(command[command.index("--python") + 1]), command[command.index("--") + 1:]
        if script.name == "build.py":
            log.write_text("LOG built\n", encoding="utf-8")
            if "BROKEN" in script.read_text(encoding="utf-8"):
                raise RuntimeError("blender process failed (1)")
            assert (Path(arguments[1]) / "direct_kit.py").is_file()
            Path(arguments[1], "asset.glb").write_bytes(b"glb" + b"".join(Path(p).read_bytes() for p in arguments[2:]))
        else:
            text = (Path(arguments[1]) / "params.json").read_text(encoding="utf-8")
            report = {"size_m": [1, 1.5, 2], "lowest_z": 0, "triangles": json.loads(text).get("triangles", 120),
                      "open_edges": 3, "materials": 1, "images": [["skin", 2048, 1024]], "shape": "shape" in arguments,
                      "parts": {"body": {"triangles": 100, "open_edges": 0}}, "pictures": {"compare.png": "a, b"},
                      "seen_flags": arguments[2:]}
            Path(arguments[1], "check.json").write_text(json.dumps(report), encoding="utf-8")

    monkeypatch.setattr(module, "run", blender)
    monkeypatch.setattr(module, "executable", lambda root, kind: "blender")
    monkeypatch.setattr(module, "apply_process_resources", lambda root: None)
    return module


@pytest.fixture
def work(direct, tmp_path):
    def create(*options):
        folder = tmp_path / "work"
        direct.main(["start", str(folder), "--height", "2", *options])
        (folder / "build.py").write_text("pass", encoding="utf-8")
        return folder

    return create


def play(direct, folder, name, *options):
    direct.main(["round", str(folder)])
    direct.main(["judge", str(folder), name, *(options if "--review" in options else ["--note", "seen", *options])])
    return direct.state(folder, direct.config(folder))["next"]


def change(folder, **values):
    path = folder / "direct.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **values}), encoding="utf-8")


def answer(folder, met, gain=True, **more):
    """What a separate judge hands back; met maps criterion numbers to a verdict."""
    path = folder / "answer.json"
    path.write_text(json.dumps({"judge": "someone else", "gain": gain, "note": "ears", "faults": ["ears"], "enough": False, **more,
                                "criteria": {str(k): {"met": v, "why": "-"} for k, v in met.items()}}), encoding="utf-8")
    return "--review", str(path)


def test_default_is_six_rounds_and_failed_builds_do_not_count(direct, work):
    folder = work()
    assert direct.config(folder)["rounds"] == 6
    (folder / "build.py").write_text("BROKEN", encoding="utf-8")
    with pytest.raises(SystemExit, match="does not count as a round"):
        direct.main(["round", str(folder)])
    assert (folder / "f01/build.py").is_file() and not (folder / "building").exists()
    (folder / "build.py").write_text("pass", encoding="utf-8")
    for number in range(1, 7):
        step = play(direct, folder, f"r{number:02d}")
    assert step == "finish r06: the round limit is reached"
    with pytest.raises(SystemExit, match="No more rounds: the round limit"):
        direct.main(["round", str(folder)])


def test_chosen_number_passes_nine_and_can_be_raised(direct, work):
    folder = work("--rounds", "11")
    for number in range(1, 12):
        step = play(direct, folder, f"r{number:02d}")
    assert "limit is reached" in step and (folder / "r11").is_dir()
    change(folder, rounds=12)
    assert direct.state(folder, direct.config(folder))["next"] == "round 12 of 12"


def test_unlimited_run_ends_only_when_a_separate_judge_accepts_one_finished_round(direct, work):
    with pytest.raises(SystemExit, match="judged from the pictures"):
        work("--rounds", "unlimited")
    with pytest.raises(SystemExit, match="judged from the pictures"):
        work("--rounds", "unlimited", "--criterion", "triangles <= 500")
    folder = work("--rounds", "unlimited", "--criterion", "ears stand up", "--criterion", "tail is white",
                  "--triangles", "110")
    direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="did not build the model"):  # The builder cannot pass its own work.
        direct.main(["judge", str(folder), "r01", "--met", "1", "2", "--note", "perfect"])
    direct.main(["judge", str(folder), "r01", *answer(folder, {1: True, 2: True})])
    assert "shape only" in direct.state(folder, direct.config(folder))["next"]  # Untextured rounds end nothing.
    play(direct, folder, "r02", *answer(folder, {1: True, 2: False}))
    assert play(direct, folder, "r03", *answer(folder, {1: False, 2: True})) == "round 4 (no limit)"
    # Both sentences are met now, but the measured limit is not, whatever the judge says.
    assert play(direct, folder, "r04", *answer(folder, {1: True, 2: True})) == "round 5 (no limit)"
    assert direct.state(folder, direct.config(folder))["unmet"] == ["triangles <= 110"]
    (folder / "params.json").write_text('{"triangles": 90}', encoding="utf-8")
    assert play(direct, folder, "r05", *answer(folder, {1: True, 2: True})) == "finish r05: every criterion is met"
    with pytest.raises(SystemExit, match="No more rounds: every criterion is met"):
        direct.main(["round", str(folder)])
    change(folder, criteria=["ears stand up", "tail is white", "eyes are amber"])  # A new wish reopens the run.
    assert direct.state(folder, direct.config(folder))["next"] == "round 6 (no limit)"


def test_unlimited_run_really_stops_after_six_rounds_without_gain(direct, work):
    folder = work("--rounds", "unlimited", "--criterion", "ears stand up")
    play(direct, folder, "r01", *answer(folder, {1: False}, gain=False))  # Nothing to compare with: counts as a gain.
    play(direct, folder, "r02", *answer(folder, {1: False}))
    for number in range(3, 9):
        step = play(direct, folder, f"r{number:02d}", *answer(folder, {1: False}, gain=False))
        assert ("rebuild the weakest part" in step) == (5 <= number < 8)
    assert step == "finish r02: no visible gain in 6 rounds; name what is unmet"
    with pytest.raises(SystemExit, match="No more rounds: no visible gain"):
        direct.main(["round", str(folder)])
    assert json.loads((folder / "r08/check.json").read_text(encoding="utf-8"))["seen_flags"][-1] == "earlier=r02"
    change(folder, rounds=10)  # Only the user's number continues it.
    direct.main(["round", str(folder)])


def test_time_limit_starts_no_further_round(direct, work):
    folder = work("--hours", "2")
    play(direct, folder, "r01")
    change(folder, started=(datetime.now().astimezone() - timedelta(hours=2.1)).isoformat())
    assert direct.state(folder, direct.config(folder))["next"] == "finish r01: the time limit of 2 hours is reached"
    with pytest.raises(SystemExit, match="time limit"):
        direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="hours must be positive"):
        change(folder, hours=0)
        direct.config(folder)


def test_measured_criteria(direct, tmp_path):
    marks = {"nose": {"px_off": 4.0}, "chin": {"px_off": 9.5}}
    report = {"size_m": [1, 1.5, 2], "lowest_z": 0, "triangles": 45000, "open_edges": 3, "materials": 1, "images": [],
              "parts": {"left ear": {"triangles": 7, "open_edges": 0, "components": 1, "non_manifold_edges": 2}},
              "landmarks": marks}
    for text, expected in {
            "triangles <= 45,000": True, "triangles < 45000": False, "height >= 1.95": True, "depth=1.5": True,
            "open_edges:left ear = 0": True, "open_edges = 0": False, "open_edges:tail = 0": False, "image_px <= 2048": True,
            "components:left ear = 1": True, "non_manifold_edges:left ear = 0": False,
            "components:tail = 0": False, "non_manifold_edges = 0": False,
            "landmark_px <= 5": False, "landmark_px:nose <= 5": True, "landmark_px:tail <= 5": False}.items():
        assert direct.meets(text, report) is expected, text
    assert not direct.meets("landmark_px <= 99", {**report, "landmarks": {**marks, "ear": {"problem": "missing"}}})
    assert not direct.meets("landmark_px <= 99", {**report, "landmarks": {}})
    assert direct.measure("height of the ears equals the muzzle") is None
    for wrong in ("triangles <= many", "tris <= 5", "width:body < 1", "height: 2"):
        with pytest.raises(SystemExit, match="Cannot measure"):
            direct.main(["start", str(tmp_path / "x"), "--height", "1", "--criterion", wrong])
    assert not (tmp_path / "x").exists()


def test_builder_may_judge_a_limited_run_but_not_the_numbers(direct, work):
    folder = work("--criterion", "ears stand up", "--triangles", "200", "--shape-rounds", "0")
    direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="The others are measured"):
        direct.main(["judge", str(folder), "r01", "--met", "1", "2", "--note", "x"])
    with pytest.raises(SystemExit, match="Give --note"):
        direct.main(["judge", str(folder), "r01"])
    direct.main(["judge", str(folder), "r01", "--met", "1", "--note", "x"])
    assert direct.state(folder, direct.config(folder))["next"] == "finish r01: every criterion is met"
    direct.main(["round", str(folder)])  # Advice only: a limited run may use its rounds.


def test_numbers_alone_never_finish_a_run(direct, work):
    folder = work("--triangles", "200", "--shape-rounds", "0")
    assert play(direct, folder, "r01") == "round 2 of 6"


DONE = {"faults": [], "enough": True}


def test_limited_run_ends_early_when_no_fault_is_left(direct, work):
    folder = work("--triangles", "200", "--shape-rounds", "1")
    direct.main(["round", str(folder)])
    assert "`enough`" not in (folder / "r01/review.md").read_text(encoding="utf-8")  # A shape round is never finished.
    direct.main(["judge", str(folder), "r01", *answer(folder, {}, **DONE)])
    assert direct.state(folder, direct.config(folder))["next"] == "round 2 of 6"
    direct.main(["round", str(folder)])
    assert "`enough`" in (folder / "r02/review.md").read_text(encoding="utf-8")
    for bad in ({"enough": None}, {"enough": "true", "faults": []}, {"faults": "none"}, {"enough": True, "faults": ["a hole"]}):
        with pytest.raises(SystemExit, match="true only without a fault"):
            direct.main(["judge", str(folder), "r02", *answer(folder, {}, **bad)])
    direct.main(["judge", str(folder), "r02", *answer(folder, {})])
    assert direct.state(folder, direct.config(folder))["judged"]["r02"]["faults"] == ["ears"]
    (folder / "params.json").write_text(json.dumps({"triangles": 300}), encoding="utf-8")
    assert play(direct, folder, "r03", *answer(folder, {}, **DONE)) == "round 4 of 6"  # Too many triangles.
    (folder / "params.json").write_text(json.dumps({"triangles": 150}), encoding="utf-8")
    assert play(direct, folder, "r04", "--enough") == "finish r04: no visible fault is left and every number is met"


def test_all_rounds_are_used_when_the_user_wants_them(direct, work):
    folder = work("--rounds", "2", "--shape-rounds", "0", "--all-rounds")
    direct.main(["round", str(folder)])
    assert "`enough`" not in (folder / "r01/review.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="does not count here"):
        direct.main(["judge", str(folder), "r01", "--note", "x", "--enough"])
    direct.main(["judge", str(folder), "r01", "--note", "x"])
    assert direct.state(folder, direct.config(folder))["next"] == "round 2 of 2"
    assert play(direct, folder, "r02", "--no-gain") == "finish r01: the round limit is reached"
    change(folder, rounds="unlimited", criteria=["ears stand up"])
    with pytest.raises(SystemExit, match="needs a number of rounds"):
        direct.config(folder)


def test_criteria_for_the_eyes_decide_instead(direct, work):
    folder = work("--criterion", "ears stand up", "--shape-rounds", "0")
    direct.main(["round", str(folder)])
    assert "`enough`" not in (folder / "r01/review.md").read_text(encoding="utf-8")
    direct.main(["judge", str(folder), "r01", *answer(folder, {1: False}, **DONE)])
    assert direct.state(folder, direct.config(folder))["next"] == "round 2 of 6"
    assert play(direct, folder, "r02", *answer(folder, {1: True})) == "finish r02: every criterion is met"


def test_incomplete_review_is_refused(direct, work):
    folder = work("--rounds", "unlimited", "--criterion", "ears stand up", "--criterion", "tail is white")
    direct.main(["round", str(folder)])
    request = (folder / "r01/review.md").read_text(encoding="utf-8")
    assert "1. ears stand up" in request and "2. tail is white" in request and "shape round" in request
    for bad in ({1: True}, {1: True, 2: "yes"}):
        with pytest.raises(SystemExit, match="The review"):
            direct.main(["judge", str(folder), "r01", *answer(folder, bad)])
    with pytest.raises(SystemExit):
        direct.main(["judge", str(folder), "r01", *answer(folder, {1: True, 2: True}), "--met", "1"])
    assert not (folder / "r01/judge.json").exists()


@pytest.mark.parametrize(("rounds", "expected"), [("2", 0), ("4", 1), ("6", 2), ("unlimited", 2)])
def test_shape_rounds_follow_the_length_of_the_run(direct, work, rounds, expected):
    folder = work("--rounds", rounds, "--criterion", "ears stand up")
    assert direct.config(folder)["shape_rounds"] == expected
    direct.main(["round", str(folder)])
    assert json.loads((folder / "r01/check.json").read_text(encoding="utf-8"))["shape"] is (expected > 0)


def test_landmarks_come_from_the_judge(direct, work, tmp_path):
    picture = tmp_path / "a.png"
    picture.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + struct.pack(">II", 1000, 1000) + bytes(20))
    folder = work("--reference", str(picture), "--shape-rounds", "0", "--criterion", "ears stand up",
                  "--criterion", "landmark_px:nose <= 20")
    change(folder, landmarks={"nose": [500, 400], "chin": [510, 600]})
    direct.main(["round", str(folder)])
    request = (folder / "r01/review.md").read_text(encoding="utf-8")
    assert "1. nose" in request and "2. chin" in request and '"landmarks"' in request
    for bad in ({}, {"landmarks": {"nose": [500, 400]}}, {"landmarks": {"nose": [500], "chin": None}},
                {"landmarks": {"nose": ["500", 400], "chin": None}}):
        with pytest.raises(SystemExit, match="The review"):
            direct.main(["judge", str(folder), "r01", *answer(folder, {1: True}, **bad)])
    direct.main(["judge", str(folder), "r01", *answer(folder, {1: True}, landmarks={"nose": [514, 394.5], "chin": None})])
    now = direct.state(folder, direct.config(folder))
    # The default camera sees 2 * tan(14 degrees) * 8 m = 3.99 m across 1000 pixels at the model's middle.
    assert now["judged"]["r01"]["landmarks"] == {
        "nose": "15.0 px off: 14 too far right, 5.5 too high (about 56 and 22 mm)", "chin": "not visible in the picture"}
    assert now["next"] == "finish r01: every criterion is met"
    play(direct, folder, "r02", "--met", "1")  # The builder's own verdict reads no points, so it cannot meet the number.
    assert direct.state(folder, direct.config(folder))["judged"]["r02"]["met"] == ["ears stand up"]


def test_refining_shows_the_unchanged_model_first(direct, work, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ASSET_AUTO_ROOT", str(tmp_path))
    library = tmp_path / ".assets/goblin/r1"
    library.mkdir(parents=True)
    (library / "asset.glb").write_bytes(b"BASE")
    with pytest.raises(SystemExit, match="existing GLB"):
        work("--base", str(library / "missing.glb"))
    folder = work("--base", str(library / "asset.glb"), "--rounds", "2")
    (folder / "build.py").unlink()  # Not needed for the unchanged model.
    assert "r00" in direct.state(folder, direct.config(folder))["next"]
    assert play(direct, folder, "r00", "--no-gain") == "round 1 of 2"
    assert (folder / "r00/asset.glb").read_bytes() == b"BASE"
    assert "before any change" in (folder / "r00/review.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="Missing"):
        direct.main(["round", str(folder)])
    (folder / "build.py").write_text("pass", encoding="utf-8")
    assert play(direct, folder, "r01", "--no-gain") == "round 2 of 2"
    assert (folder / "r01/asset.glb").read_bytes() == b"glbBASE"  # build.py receives the base.
    assert "than round r00" in (folder / "r01/review.md").read_text(encoding="utf-8")
    assert play(direct, folder, "r02", "--no-gain") == "finish r00: the round limit is reached"  # Nothing got better.
    for manifest in (False, True):
        if manifest:
            (library / "manifest.json").write_text("{}", encoding="utf-8")
        capsys.readouterr()
        direct.main(["finish", str(folder), "r01"])
        result = json.loads(capsys.readouterr().out)
        assert ("blender_edit_spec" in result, "import_spec" in result) == (manifest, not manifest)
    spec = result["blender_edit_spec"]
    assert (spec["asset_id"], spec["revision"], Path(spec["script"]).name) == ("goblin", "r1", "adopt.py")
    assert spec["parameters"] == {"glb": str(folder / "final/asset.glb")} and Path(spec["script"]).is_file()


def test_legacy_runs_keep_blender_without_node(direct, work, monkeypatch):
    monkeypatch.setattr(direct, "three_tools", lambda _: pytest.fail("unexpected Node dependency"))
    folder = work("--rounds", "1")
    options = direct.config(folder)
    assert options.pop("author") == "blender"
    direct.write(folder / "direct.json", options)
    assert play(direct, folder, "r01") == "finish r01: the round limit is reached"
    assert (folder / "r01/build.py").is_file()
    assert not (folder / "r01/build.mjs").exists()


def test_three_preflight_and_refinement_boundary(direct, work, tmp_path, monkeypatch):
    base = tmp_path / "model.glb"
    base.write_bytes(b"glb")
    monkeypatch.setattr(direct.shutil, "which", lambda _: None)
    with pytest.raises(SystemExit, match="refinement needs Blender"):
        work("--author", "three", "--base", str(base))
    with pytest.raises(SystemExit, match="Node.js"):
        work("--author", "three")
    assert not (tmp_path / "work").exists()
    folder = work()
    change(folder, author="unknown")
    with pytest.raises(SystemExit, match="author"):
        direct.main(["round", str(folder)])


def test_three_preflight_requires_the_locked_package(direct, tmp_path, monkeypatch):
    monkeypatch.setattr(direct.shutil, "which", lambda _: "node")
    monkeypatch.setattr(direct.subprocess, "check_output", lambda *args, **kwargs: "true\n")
    with pytest.raises(SystemExit, match="package-lock.json"):
        direct.three_tools(tmp_path)
    web = tmp_path / "web"
    package = web / "node_modules/three"
    package.mkdir(parents=True)
    direct.write(web / "package-lock.json", {"packages": {"node_modules/three": {"version": "1.2.3"}}})
    with pytest.raises(SystemExit, match="npm --prefix web ci"):
        direct.three_tools(tmp_path)
    for file in ("build/three.module.js", "build/three.core.js", "examples/jsm/exporters/GLTFExporter.js"):
        (package / file).parent.mkdir(parents=True, exist_ok=True)
        (package / file).touch()
    direct.write(package / "package.json", {"version": "1.0.0"})
    with pytest.raises(SystemExit, match="three@1.2.3"):
        direct.three_tools(tmp_path)
    direct.write(package / "package.json", {"version": "1.2.3"})
    assert direct.three_tools(tmp_path) == ("node", "1.2.3")


def test_three_rounds_use_the_selected_source_and_keep_review_rules(direct, work, monkeypatch, capsys):
    monkeypatch.setattr(direct, "three_tools", lambda _: ("node", "1.2.3"))
    check = direct.run

    def launch(root, runtime, command, *, log, timeout):
        if runtime == "blender":
            assert Path(command[command.index("--python") + 1]).name == "check.py"
            return check(root, runtime, command, log=log, timeout=timeout)
        assert runtime is None and timeout and command == ["node", str(log.parent / direct.EXPORTER), str(root)]
        assert (log.parent / direct.EXPORTER).is_file()
        assert not (log.parent / "build.py").exists()
        snapshot = (log.parent / "build.mjs").read_bytes()
        if snapshot == b"broken":
            raise RuntimeError("None process failed (1)")
        direct.write(log.parent / "author.json", {"author": "three", "three_version": "1.2.3"})
        (log.parent / "asset.glb").write_bytes(snapshot)

    monkeypatch.setattr(direct, "run", launch)
    folder = work("--author", "three", "--rounds", "2")
    script = folder / "build.mjs"
    with pytest.raises(SystemExit, match="Missing .*build.mjs"):
        direct.main(["round", str(folder)])  # Never use a stray build.py.
    script.write_bytes(b"broken")
    with pytest.raises(SystemExit, match="does not count.*\\nNode.js process failed"):
        direct.main(["round", str(folder)])
    assert (folder / "f01/build.mjs").read_bytes() == b"broken"
    script.write_bytes(b"first")
    change(folder, three_version="1.1.0")
    with pytest.raises(SystemExit, match="Restore it"):
        direct.main(["round", str(folder)])
    change(folder, three_version="1.2.3")
    direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="no verdict"):
        direct.main(["round", str(folder)])
    direct.main(["judge", str(folder), "r01", "--note", "check the profile"])
    script.write_bytes(b"second")
    assert play(direct, folder, "r02", "--no-gain").startswith("finish r01")
    capsys.readouterr()
    direct.main(["finish", str(folder), "r01"])
    result = json.loads(capsys.readouterr().out)
    final = folder / "final"
    assert result["author"] == "three" and "Three.js" in result["import_spec"]["prompt"]
    assert direct.read(final / "summary.json")["three_version"] == "1.2.3"
    assert (final / "asset.glb").read_bytes() == (final / "build.mjs").read_bytes() == b"first"
    assert (final / direct.EXPORTER).is_file() and not (final / "build.py").exists()
    change(folder, author="blender")
    with pytest.raises(SystemExit, match="new folder"):
        direct.main(["status", str(folder)])


def test_rounds_past_ninety_nine_stay_in_order(direct, tmp_path):
    for name in ("r99", "r100", "r02"):
        (tmp_path / name).mkdir()
    assert [p.name for p in direct.folders(tmp_path, "r")] == ["r02", "r99", "r100"]


def test_rounds_option_rejects_other_words(direct, tmp_path):
    for value in ("0", "-3", "many", "2.5"):
        with pytest.raises(SystemExit):
            direct.main(["start", str(tmp_path / "x"), "--height", "1", "--rounds", value])
    assert not (tmp_path / "x").exists()


def test_a_round_must_be_judged_before_the_next_and_before_finishing(direct, work, capsys):
    folder = work("--criterion", "closed")
    direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="r01 has no verdict yet"):
        direct.main(["round", str(folder)])
    with pytest.raises(SystemExit, match="has not been judged"):
        direct.main(["finish", str(folder), "r01"])
    direct.main(["judge", str(folder), "r01", "--note", "open seam"])
    capsys.readouterr()
    direct.main(["finish", str(folder), "r01"])
    result = json.loads(capsys.readouterr().out)
    assert result["unmet_criteria"] == ["closed"] and result["judged_by"] == "builder" and result["shape_only"]
    assert result["import_spec"]["provider"] == "import" and result["import_spec"]["triangle_budget"] == 1000
    assert (folder / "final/asset.glb").is_file()


# Cameras used for real references: a wide gate, a long-lens fox and an upright goblin.
@pytest.mark.parametrize(("height", "size", "camera"), [
    (2.6, [1312, 1199], {"location": [-4.40, -5.85, 2.20], "pitch": 8.0, "yaw": -36.6, "fov": 27.0, "shift": [0, 0]}),
    (.62, [1536, 1024], {"location": [2.3538, -2.7199, .533], "pitch": 3.55, "yaw": 40.87, "fov": 16.03,
                         "shift": [-.0223, -.0161]}),
    (1.45, [864, 1152], {"location": [1.6914, -4.4383, 1.1337], "pitch": 4.91, "yaw": 20.86, "fov": 16.12,
                         "shift": [-.04, -.0137]}),
])
def test_camera_fit_recovers_the_picture(direct, height, size, camera):
    def grid(*heights):
        return [(x * height * .4, y * height * .25, z * height) for x in (-1, 1) for y in (-1, 1) for z in heights]

    fitted = direct.fit([{"at": at, "pixel": direct.project(camera, size, at)} for at in grid(0, .9)], size, height)
    for at in grid(.2, .5, 1):  # Points that were not used for the fit.
        assert math.dist(direct.project(fitted, size, at), direct.project(camera, size, at)) < 3


def test_reference_size_comes_from_the_file(direct, tmp_path):
    png, jpeg, other = tmp_path / "a.png", tmp_path / "a.jpg", tmp_path / "a.webp"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + struct.pack(">II", 640, 480) + bytes(20))
    jpeg.write_bytes(b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + bytes(14) + b"\xff\xc0"
                     + struct.pack(">HBHH", 17, 8, 480, 640) + bytes(20))
    other.write_bytes(b"RIFF0000WEBP")
    assert direct.image_size(png) == direct.image_size(jpeg) == [640, 480]
    with pytest.raises(SystemExit, match="PNG or JPEG"):
        direct.image_size(other)
