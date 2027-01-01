"""Ugovor izmedju Remi OS servera i iOS companion kita (Swift `RemiCompanionKit`).

JSON fixture se dekodira u Swift model `CompanionState`/`ParentalPatchResponse`; ovde
proveravamo da server vraca tacno isti oblik (kljucevi + tipovi) za companion API.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app
from remi_os.paths import AppPaths
from remi_os.runtime import build_runtime

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "ios"
    / "RemiCompanionKit"
    / "Tests"
    / "RemiCompanionKitTests"
    / "Fixtures"
    / "companion_state.json"
)

pytestmark = pytest.mark.skipif(not FIXTURE.is_file(), reason="iOS fixture nije dostupan u pakovanju")


def _kind(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _check_shape(expected, actual, path="$"):
    ek, ak = _kind(expected), _kind(actual)
    assert ek == ak or {ek, ak} <= {"number", "null"}, f"{path}: tip {ak} != {ek}"
    if ek == "object":
        assert set(actual.keys()) == set(expected.keys()), (
            f"{path}: kljucevi {sorted(actual.keys())} != {sorted(expected.keys())}"
        )
        for key in expected:
            _check_shape(expected[key], actual[key], f"{path}.{key}")
    elif ek == "list" and expected and actual:
        for i, item in enumerate(actual):
            _check_shape(expected[0], item, f"{path}[{i}]")


def _runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.parental.daily_limit_min = 30
    # Prazno tiho vreme da test ne zavisi od doba dana (nocu bi blocked bio "bedtime").
    rt.config.parental.bedtime_start = ""
    rt.config.parental.bedtime_end = ""
    rt.config.save(paths)
    rt.engine.log_turn("Zdravo Remi", "Ćao! Ja sam Remi.")
    return rt


def test_companion_state_matches_ios_fixture(tmp_path):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    rt = _runtime(tmp_path)
    token = rt.config.server.token
    app = create_app(rt)
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        r = lan.get("/api/companion/state", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        state = r.json()
        _check_shape(fixture, state)
        assert any(turn["user"] == "Zdravo Remi" for turn in state["recent"])
        assert "/sim?token=" in state["pairing"]["sim_url"]
        assert "/companion?token=" in state["pairing"]["companion_url"]


def test_companion_settings_matches_ios_model(tmp_path):
    rt = _runtime(tmp_path)
    token = rt.config.server.token
    app = create_app(rt)
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        r = lan.post(
            "/api/companion/settings",
            headers={"Authorization": f"Bearer {token}"},
            json={"daily_limit_min": 15, "bedtime_start": "20:30", "bedtime_end": "06:30"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True
        assert set(data["parental"].keys()) == {"daily_limit_min", "bedtime_start", "bedtime_end"}
        assert data["parental"] == {
            "daily_limit_min": 15,
            "bedtime_start": "20:30",
            "bedtime_end": "06:30",
        }
