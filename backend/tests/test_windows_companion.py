"""Tests for the standalone Windows remote-command companion helpers."""
from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_companion():
    path = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "windows_companion.py"
    )
    spec = importlib.util.spec_from_file_location("jalora_windows_companion", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_windows_companion_module_and_idempotency_state_exist():
    module = _load_companion()
    assert callable(module.request_json)
    assert callable(module.run)
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "windows_companion.py"
    )
    content = script.read_text(encoding="utf-8")
    assert "JALORA_DEVICE_TOKEN" in content
    assert "remote-commands/target" in content
    assert "remote-commands/{command_id}/opened" in content
