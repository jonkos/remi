"""Testovi za downloader.py (resume, SHA-256, progres) sa lokalnim HTTP serverom."""

from __future__ import annotations

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from remi_os.llm.downloader import DownloadError, ModelDownloader, download_file, sha256_file


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # tisina u testovima
        pass

    def do_GET(self):
        data = self.server.payload
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes=") and self.server.support_range:
            start = int(rng[6:].split("-")[0])
            body = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture()
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.payload = b""
    srv.support_range = True
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def url_for(srv, path="/file.bin"):
    return f"http://127.0.0.1:{srv.server_address[1]}{path}"


def test_download_new_file_and_verify(server, tmp_path):
    payload = b"Zdravo Remi! " * 50000
    server.payload = payload
    sha = hashlib.sha256(payload).hexdigest()
    seen: list[tuple[int, int | None]] = []
    dest = tmp_path / "model.gguf"
    out = download_file(url_for(server), dest, sha256=sha, expected_size=len(payload),
                        progress=lambda d, t: seen.append((d, t)))
    assert out == dest
    assert dest.read_bytes() == payload
    assert not dest.with_name(dest.name + ".part").exists()
    assert seen and seen[-1] == (len(payload), len(payload))
    assert all(a[0] <= b[0] for a, b in zip(seen, seen[1:]))


def test_already_complete_is_skipped(server, tmp_path):
    payload = b"x" * 1000
    server.payload = payload
    dest = tmp_path / "file.bin"
    dest.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()
    out = download_file(url_for(server), dest, sha256=sha, expected_size=1000)
    assert out == dest and dest.read_bytes() == payload


def test_resume_from_part(server, tmp_path):
    payload = bytes(range(256)) * 400
    server.payload = payload
    sha = hashlib.sha256(payload).hexdigest()
    dest = tmp_path / "model.gguf"
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(payload[:10000])
    out = download_file(url_for(server), dest, sha256=sha, expected_size=len(payload))
    assert out.read_bytes() == payload
    assert not part.exists()


def test_resume_restarts_when_server_ignores_range(server, tmp_path):
    payload = b"abcdefgh" * 5000
    server.payload = payload
    server.support_range = False
    sha = hashlib.sha256(payload).hexdigest()
    dest = tmp_path / "model.gguf"
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(payload[:5000])
    out = download_file(url_for(server), dest, sha256=sha, expected_size=len(payload))
    assert out.read_bytes() == payload


def test_sha_mismatch_raises_and_removes_part(server, tmp_path):
    server.payload = b"pogresan sadrzaj" * 1000
    dest = tmp_path / "model.gguf"
    with pytest.raises(DownloadError):
        download_file(url_for(server), dest, sha256="0" * 64, expected_size=len(server.payload))
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


def test_size_mismatch_raises(server, tmp_path):
    server.payload = b"kratko"
    dest = tmp_path / "model.gguf"
    with pytest.raises(DownloadError):
        download_file(url_for(server), dest, expected_size=10_000)
    assert not dest.exists()


def test_cancel_event(server, tmp_path):
    server.payload = b"z" * 200_000
    dest = tmp_path / "model.gguf"
    ev = threading.Event()
    ev.set()

    def progress(done, total):
        pass

    with pytest.raises(DownloadError):
        download_file(url_for(server), dest, cancel_event=ev, progress=progress)
    assert not dest.exists()


def test_sha256_file(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"abc")
    assert sha256_file(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_model_downloader_initial_status(tmp_path):
    from remi_os.paths import AppPaths

    d = ModelDownloader(AppPaths(tmp_path))
    st = d.status()
    assert st["active"] is False
    assert st["percent"] == 0.0
    assert d.is_downloaded("nema-ovog") is False
