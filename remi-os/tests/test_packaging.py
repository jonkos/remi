"""Testovi za packaging/fetch_assets.py (na malim lokalnim assetima, bez pravih downloada)."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

FETCH_PATH = Path(__file__).resolve().parent.parent / "packaging" / "fetch_assets.py"


def _load_fetch():
    spec = importlib.util.spec_from_file_location("fetch_assets", FETCH_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.lstrip("/")
        data = self.server.files.get(path)
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture()
def files_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.files = {}
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def test_fetch_assets_zip_and_files(tmp_path, files_server):
    fetch = _load_fetch()
    zbytes = io.BytesIO()
    with zipfile.ZipFile(zbytes, "w") as zf:
        zf.writestr("llama-server.exe", b"EXE")
        zf.writestr("ggml.dll", b"DLL")
        zf.writestr("other.txt", b"nope")
        zf.writestr("../evil.txt", b"evil")
    zdata = zbytes.getvalue()
    voice = b"ONNX-DATA"
    files_server.files = {
        "llama.zip": zdata,
        "voice.onnx": voice,
    }
    base = f"http://127.0.0.1:{files_server.server_address[1]}"
    root = tmp_path / "remi-os"
    (root / "packaging").mkdir(parents=True)
    manifest = {
        "version": 1,
        "platforms": {"windows": {"assets": [
            {
                "name": "llama", "kind": "zip", "url": base + "/llama.zip",
                "sha256": hashlib.sha256(zdata).hexdigest(), "size": len(zdata),
                "files": ["llama-server.exe", "*.dll"], "dest": "llama/cpu", "required": True,
            },
            {
                "name": "voice", "kind": "files", "dest": "voices/piper", "required": True,
                "files": [{"url": base + "/voice.onnx", "filename": "v.onnx",
                           "sha256": hashlib.sha256(voice).hexdigest(), "size": len(voice)}],
            },
        ]}},
    }
    (root / "packaging" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    rc = fetch.main(["--platform", "windows", "--root", str(root)])
    assert rc == 0
    out_bin = root / "packaging" / "assets" / "windows" / "llama" / "cpu"
    assert (out_bin / "llama-server.exe").read_bytes() == b"EXE"
    assert (out_bin / "ggml.dll").read_bytes() == b"DLL"
    assert not (out_bin / "other.txt").exists()
    assert not (out_bin / "evil.txt").exists()
    assert not (root / "packaging" / "assets" / "windows" / "evil.txt").exists()
    out_voice = root / "packaging" / "assets" / "windows" / "voices" / "piper"
    assert (out_voice / "v.onnx").read_bytes() == voice

    # --check prolazi
    assert fetch.main(["--platform", "windows", "--root", str(root), "--check"]) == 0

    # neispravan SHA-256 -> neuspeh i fajl se ne instalira
    manifest["platforms"]["windows"]["assets"][0]["sha256"] = "0" * 64
    (root / "packaging" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rc = fetch.main(["--platform", "windows", "--root", str(root), "--only", "llama", "--force"])
    assert rc == 1


def test_fetch_assets_list_and_unknown_platform(tmp_path):
    fetch = _load_fetch()
    root = tmp_path / "remi-os"
    (root / "packaging").mkdir(parents=True)
    manifest = {"version": 1, "platforms": {"windows": {"assets": []}}}
    (root / "packaging" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert fetch.main(["--platform", "windows", "--root", str(root), "--list"]) == 0
    assert fetch.main(["--platform", "nesto", "--root", str(root)]) == 1


def test_real_manifest_is_valid():
    manifest = json.loads((FETCH_PATH.parent / "manifest.json").read_text(encoding="utf-8"))
    assets = manifest["platforms"]["windows"]["assets"]
    names = [a["name"] for a in assets]
    assert len(names) == len(set(names))
    assert "llama-server-cpu" in names and "ffmpeg" in names and "piper-voice-sr" in names
    for a in assets:
        assert a["kind"] in ("zip", "files")
        assert a["dest"]
        if a["kind"] == "zip":
            assert a["url"].startswith("https://")
            assert len(a["sha256"]) == 64
        else:
            for f in a["files"]:
                assert f["url"].startswith("https://")
                assert len(f["sha256"]) == 64
