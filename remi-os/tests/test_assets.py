"""Provere statickih artefakata u repozitorijumu (one-click flasher, factory firmware)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLASH_DIR = REPO_ROOT / "site" / "flash"
SITE_DIR = REPO_ROOT / "site"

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
    assert "esp-web-tools" in html
    assert "<esp-web-install-button" in html
    assert 'manifest="manifest.json"' in html
    # nema development IP adresa / tajni u javnoj flasher stranici
    assert "192.168." not in html
    assert "token=" not in html.lower()


def test_firmware_factory_build_is_wired():
    pio = (REPO_ROOT / "firmware" / "platformio.ini").read_text(encoding="utf-8")
    assert "[env:remi185_factory]" in pio
    assert "remi185_factory" in pio
    assert (REPO_ROOT / "firmware" / "scripts" / "build_factory.py").exists()


def test_install_site_has_downloads_guide_and_demo():
    html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    assert "uputstvo za instalaciju" in html.lower()
    for asset in ("RemiOS-Setup.exe", "RemiOS-linux-x64.tar.gz", "RemiOS-linux-arm64.tar.gz"):
        assert asset in html, asset
        assert f"releases/download/v0.1.0-preview/{asset}" in html, asset
    assert "__SHA_" not in html
    assert 'href="flash/"' in html
    assert 'src="demo/remi-os-demo.mp4"' in html
    assert 'poster="demo/remi-os-demo-poster.jpg"' in html
    # linkovi na strance/uputstva
    assert (SITE_DIR / "flash" / "index.html").is_file()
    assert (REPO_ROOT / "docs" / "INSTALL.md").is_file()


def test_install_site_demo_video_exists():
    video = SITE_DIR / "demo" / "remi-os-demo.mp4"
    poster = SITE_DIR / "demo" / "remi-os-demo-poster.jpg"
    assert video.is_file(), f"nedostaje demo video: {video}"
    assert poster.is_file(), f"nedostaje poster: {poster}"
    data = video.read_bytes()
    assert len(data) > 500_000
    assert b"ftyp" in data[:64]
    assert poster.read_bytes()[:2] == b"\xff\xd8"


def test_install_docs_cover_platforms():
    md = (REPO_ROOT / "docs" / "INSTALL.md").read_text(encoding="utf-8")
    for needle in ("Windows 10/11", "Linux x64", "Raspberry Pi", "/sim", "flash", "SHA256SUMS"):
        assert needle in md, needle


def test_record_demo_help():
    script = REPO_ROOT / "remi-os" / "scripts" / "record_demo.py"
    r = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "--out" in r.stdout and "--no-voice" in r.stdout
