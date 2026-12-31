"""Testovi za i18n: izbor jezika, prevodi UI fajlova i backend poruka."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app
from remi_os.config import Config
from remi_os.i18n import (
    DEFAULT_LANGUAGE,
    current_language,
    normalize_language,
    reset_language,
    set_language,
    tr,
)
from remi_os.llm.catalog import MODELS
from remi_os.paths import AppPaths
from remi_os.robots import ROBOT_PROFILES
from remi_os.runtime import build_runtime

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.save(paths)
    return rt


def test_normalize_language():
    assert normalize_language("en") == "en"
    assert normalize_language("en-US") == "en"
    assert normalize_language("sr") == "sr"
    assert normalize_language("sr-Latn") == "sr"
    assert normalize_language("sr_RS") == "sr"
    assert normalize_language("") is None
    assert normalize_language("de") is None
    assert normalize_language(None) is None


def test_tr_uses_context_language():
    assert DEFAULT_LANGUAGE == "en"
    assert tr("zdravo", "hello") == "hello"
    token = set_language("sr")
    try:
        assert current_language() == "sr"
        assert tr("zdravo", "hello") == "zdravo"
    finally:
        reset_language(token)
    assert current_language() == "en"
    assert tr("zdravo", "hello") == "hello"


def test_default_config_language_is_english():
    assert Config().language == "en"
    assert Config.from_dict({}).language == "en"
    # srpski ostaje moguc u config-u
    assert Config.from_dict({"language": "sr"}).language == "sr"


def test_english_ui_files_are_in_sync():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_ui_en.py"), "--check"],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_robot_and_catalog_follow_language():
    p = ROBOT_PROFILES[0]
    assert "Remi firmware" in p.as_dict()["description"]
    token = set_language("sr")
    try:
        assert "Remi firmware-om" in p.as_dict()["description"]
    finally:
        reset_language(token)
    assert "without a graphics card" in MODELS[0].as_dict()["description"]
    token = set_language("sr")
    try:
        assert "bez graficke kartice" in MODELS[0].as_dict()["description"]
    finally:
        reset_language(token)


def test_api_messages_follow_request_language(runtime):
    app = create_app(runtime)
    with TestClient(app) as client:
        # default (config language = en): engleska poruka
        r = client.post("/api/setup/config", json={"server": {"token": ""}})
        assert r.status_code == 400
        assert "must not be empty" in r.json()["detail"]

        # header bira srpski
        r = client.post("/api/setup/config", json={"server": {"token": ""}},
                        headers={"X-Remi-Lang": "sr"})
        assert r.status_code == 400
        assert "ne sme biti prazan" in r.json()["detail"]

        # query parametar ima prednost nad header-om
        r = client.post("/api/setup/config?lang=sr", json={"server": {"token": ""}},
                        headers={"X-Remi-Lang": "en"})
        assert r.status_code == 400
        assert "ne sme biti prazan" in r.json()["detail"]

        # robot profili u engleskom po defaultu i srpski na zahtev
        en = client.get("/api/setup/state").json()["robot_profiles"]
        sr = client.get("/api/setup/state?lang=sr").json()["robot_profiles"]
        assert any("Flash the Remi firmware" in s for p in en if p["id"] == "remi-esp32" for s in p["steps"])
        assert any("Flešuj Remi firmware" in s for p in sr if p["id"] == "remi-esp32" for s in p["steps"])

        # manifest prati jezik
        assert client.get("/manifest.webmanifest").json()["lang"] == "en"
        assert client.get("/manifest.webmanifest?lang=sr").json()["lang"] == "sr"


def test_loopback_block_message_follows_language(runtime):
    app = create_app(runtime)
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        assert "Allowed only from this computer" in lan.get("/api/setup/state").text
        assert "Dozvoljeno samo sa ovog racunara" in lan.get("/api/setup/state?lang=sr").text
