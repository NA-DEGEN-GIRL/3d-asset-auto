"""Optional hair tool in the skill folder: pins, platform refusal and reuse of a previewed simulation.

Blender, AnyHair and ffmpeg are replaced, so nothing is installed, simulated or rendered here.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / ".agents/skills/3d-assets/scripts/hair/hair.py"


@pytest.fixture
def hair():
    spec = importlib.util.spec_from_file_location("hair_tool_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lock_pins_the_declared_release(hair, monkeypatch):
    first, digest = hair.LOCK.read_text(encoding="utf-8").splitlines()[:2]
    assert f"/v{hair.VERSION}/anyhair-{hair.VERSION}-" in first
    assert "--hash=sha256:" in digest
    monkeypatch.delenv("ASSET_AUTO_ROOT", raising=False)
    assert hair.runtime_root() == ROOT


def test_setup_refuses_hosts_without_a_release(hair, monkeypatch, tmp_path):
    monkeypatch.setattr(hair.platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(hair.subprocess, "run", lambda *a, **k: pytest.fail("must not install"))
    with pytest.raises(SystemExit, match="Windows x64 only"):
        hair.setup(tmp_path)


def test_full_render_reuses_the_previewed_motion(hair, monkeypatch, tmp_path):
    stages = []

    def blender(root, runtime, command, *, log):
        stage, frames = command[-4], command[-1]
        stages.append(stage)
        if stage == "render":
            Path(frames).mkdir()
            (Path(frames) / "front_0000.png").touch()

    def child(command, **options):
        if "strands.py" in " ".join(command):
            stages.append(command[-3])
            (Path(command[-2]) / "positions").mkdir(exist_ok=True)

    monkeypatch.setenv("ASSET_AUTO_ROOT", str(tmp_path))
    monkeypatch.setattr(hair, "run", blender)
    monkeypatch.setattr(hair, "executable", lambda root, kind: "blender")
    monkeypatch.setattr(hair.subprocess, "run", child)
    monkeypatch.setattr(hair.shutil, "which", lambda name: name)
    python = hair.hair_python(tmp_path)
    python.parent.mkdir(parents=True)
    python.touch()
    mesh, body = tmp_path / "hair.glb", tmp_path / "body.glb"
    mesh.write_bytes(b"hair")
    body.write_bytes(b"body")
    command = ["wind", str(mesh), "--body", str(body), "--out", str(tmp_path / "out")]
    simulated = ["solve", "prepare", "simulate", "render"]

    hair.main([*command, "--preview"])
    assert stages == simulated
    hair.main([*command, "--preview", "--size", "900"])  # Appearance only.
    assert stages == [*simulated, "render"]
    mesh.write_bytes(b"new hair")
    hair.main([*command, "--preview"])
    assert stages == [*simulated, "render", *simulated]
    hair.main(command)
    assert stages[-1] == "render" and len(stages) == 10
    assert not (tmp_path / "out/cache/positions").exists()
    hair.main([*command, "--preview"])  # The large motion cache is gone, so it is rebuilt.
    assert stages[-4:] == simulated
