"""Testovi za packaging/fetch_assets.py (na malim lokalnim assetima, bez pravih downloada)."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tarfile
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


def test_fetch_assets_tar_files_symlinks_and_exec_bit(tmp_path, files_server):
    fetch = _load_fetch()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        def add(name, data=b"", mode=0o644, kind="file", link=""):
            ti = tarfile.TarInfo(name)
            if kind == "file":
                ti.size = len(data)
                ti.mode = mode
                tf.addfile(ti, io.BytesIO(data))
            else:
                ti.type = tarfile.SYMTYPE
                ti.linkname = link
                ti.mode = 0o777
                tf.addfile(ti)
        add("pkg/llama-server", b"ELF-BIN", mode=0o755)
        add("pkg/libggml.so.1", b"LIB-DATA", mode=0o755)
        add("pkg/libggml.so", kind="sym", link="libggml.so.1")
        add("pkg/other.txt", b"nope")
        add("../evil.txt", b"evil")
    tdata = buf.getvalue()
    files_server.files = {"llama.tar.gz": tdata}
    base = f"http://127.0.0.1:{files_server.server_address[1]}"
    root = tmp_path / "remi-os"
    (root / "packaging").mkdir(parents=True)
    manifest = {
        "version": 1,
        "platforms": {"linux": {"assets": [{
            "name": "llama", "kind": "tar", "url": base + "/llama.tar.gz",
            "sha256": hashlib.sha256(tdata).hexdigest(), "size": len(tdata),
            "files": ["llama-server", "*.so", "*.so.*"], "dest": "llama/cpu", "required": True,
        }]}},
    }
    (root / "packaging" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert fetch.main(["--platform", "linux", "--root", str(root)]) == 0
    out = root / "packaging" / "assets" / "linux" / "llama" / "cpu"
    assert (out / "llama-server").read_bytes() == b"ELF-BIN"
    assert (out / "llama-server").stat().st_mode & 0o111
    assert (out / "libggml.so.1").read_bytes() == b"LIB-DATA"
    assert (out / "libggml.so").read_bytes() == b"LIB-DATA"  # symlink se upisuje kao fajl
    assert not (out / "other.txt").exists()
    assert not (root / "packaging" / "assets" / "linux" / "evil.txt").exists()
    assert fetch.main(["--platform", "linux", "--root", str(root), "--check"]) == 0


def test_detect_platform_auto_arm64(monkeypatch):
    fetch = _load_fetch()
    platforms = {"linux": {"assets": []}, "linux-arm64": {"assets": []}, "windows": {"assets": []}}
    monkeypatch.setattr(fetch.sys, "platform", "linux")
    monkeypatch.setattr(fetch._platform_mod, "machine", lambda: "aarch64")
    assert fetch.detect_platform(platforms) == "linux-arm64"
    monkeypatch.setattr(fetch._platform_mod, "machine", lambda: "arm64")
    assert fetch.detect_platform(platforms) == "linux-arm64"
    monkeypatch.setattr(fetch._platform_mod, "machine", lambda: "x86_64")
    assert fetch.detect_platform(platforms) == "linux"
    monkeypatch.setattr(fetch.sys, "platform", "win32")
    assert fetch.detect_platform(platforms) == "windows"


def test_real_manifest_is_valid():
    manifest = json.loads((FETCH_PATH.parent / "manifest.json").read_text(encoding="utf-8"))
    assert {"windows", "linux", "linux-arm64"} <= set(manifest["platforms"])
    for plat, data in manifest["platforms"].items():
        assets = data["assets"]
        names = [a["name"] for a in assets]
        assert len(names) == len(set(names)), plat
        assert "llama-server-cpu" in names and "ffmpeg" in names
        assert {"piper-voice-sr", "piper-voice-en", "piper-voice-es"} <= set(names)
        for a in assets:
            assert a["kind"] in ("zip", "tar", "files")
            assert a["dest"]
            if a["kind"] in ("zip", "tar"):
                assert a["url"].startswith("https://")
                assert len(a["sha256"]) == 64
                assert a["size"] > 0
            else:
                for f in a["files"]:
                    assert f["url"].startswith("https://")
                    assert len(f["sha256"]) == 64
    linux = {a["name"]: a for a in manifest["platforms"]["linux"]["assets"]}
    arm = {a["name"]: a for a in manifest["platforms"]["linux-arm64"]["assets"]}
    assert "ubuntu-x64" in linux["llama-server-cpu"]["url"]
    assert "linux64" in linux["ffmpeg"]["url"]
    assert "ubuntu-arm64" in arm["llama-server-cpu"]["url"]
    assert "linuxarm64" in arm["ffmpeg"]["url"]
    assert arm["llama-server-cpu"]["files"] and "*.so" in arm["llama-server-cpu"]["files"]
