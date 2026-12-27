"""Shared guards for all tests."""

import pytest


@pytest.fixture(autouse=True)
def no_real_bridge(tmp_path, monkeypatch):
    """An installed comfy-bridge would submit real jobs to the operator's gateway; tests that need it use a mock."""
    monkeypatch.setenv("ASSET_AUTO_COMFY_BRIDGE", str(tmp_path / "no-bridge-in-tests"))
