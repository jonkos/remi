"""Provere statickih artefakata u repozitorijumu (one-click flasher, factory firmware)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLASH_DIR = REPO_ROOT / "site" / "flash"

pytestmark = pytest.mark.skipif(
    not (FLASH_DIR / "manifest.json").exists(),
    reason="repo root assets nisu dostupni (paket instaliran bez repozitorijuma)",
)


def test_flash_manifest_points_to_factory_bin():
    manifest = json.loads((FLASH_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["name"]
    assert manifest["version"]
    builds = manifest["builds"]
    assert len(builds) == 1
    build = builds[0]
    assert build["chipFamily"] == "ESP32-S3"
    parts = build["parts"]
    assert len(parts) == 1
    assert parts[0]["offset"] == 0
    bin_path = FLASH_DIR / parts[0]["path"]
    assert bin_path.exists(), f"nedostaje factory bin: {bin_path}"
    assert bin_path.stat().st_size > 500_000
    data = bin_path.read_bytes()
    # ESP32 app image pocinje magic bajtom 0xE9
    assert data[0] == 0xE9
    assert b"remi" in data.lower()


def test_flash_page_uses_esp_web_tools():
    html = (FLASH_DIR / "index.html").read_text(encoding="utf-8")
    assert 'lang="en"' in html
    assert "esp-web-tools" in html
    assert "<esp-web-install-button" in html
    assert 'manifest="manifest.json"' in html
    assert "Install Remi firmware" in html
    # nema development IP adresa / tajni u javnoj flasher stranici
    assert "192.168." not in html
    assert "token=" not in html.lower()


def test_firmware_factory_build_is_wired():
    pio = (REPO_ROOT / "firmware" / "platformio.ini").read_text(encoding="utf-8")
    assert "[env:remi185_factory]" in pio
    assert "remi185_factory" in pio
    assert (REPO_ROOT / "firmware" / "scripts" / "build_factory.py").exists()


def test_install_docs_cover_platforms():
    md = (REPO_ROOT / "docs" / "INSTALL.md").read_text(encoding="utf-8")
    for needle in ("Windows 10/11", "Linux x64", "Raspberry Pi", "/sim", "flash", "SHA256SUMS"):
        assert needle in md, needle


def test_record_demo_help():
    script = REPO_ROOT / "remi-os" / "scripts" / "record_demo.py"
    r = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "--out" in r.stdout and "--no-voice" in r.stdout
