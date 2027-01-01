"""Testovi za LLMManager sa lazno OpenAI-kompatibilnim serverom."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from remi_os.config import Config
from remi_os.llm.manager import LLMManager, openai_models
from remi_os.paths import AppPaths


LAST: dict = {}


class _FakeLLM(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            body = json.dumps({"object": "list", "data": [{"id": "lazni-model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            LAST["payload"] = json.loads(raw or b"{}")
        except Exception:  # noqa: BLE001
            LAST["payload"] = {}
        if self.path.startswith("/v1/chat/completions"):
            body = json.dumps({
                "choices": [{"message": {"role": "assistant", "content": "Zdravo, ja sam Remi."}}]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture()
def fake_llm():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeLLM)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def make_cfg(base_url, tmp_path):
    cfg = Config()
    cfg.llm.backend = "remote"
    cfg.llm.base_url = base_url
    cfg.llm.api_key = "test-key"
    cfg.llm.model = "lazni-model"
    return cfg, AppPaths(tmp_path)


def test_openai_models_probe(fake_llm):
    ok, detail, models = openai_models(fake_llm)
    assert ok is True
    assert "lazni-model" in models


def test_openai_models_unreachable():
    ok, detail, models = openai_models("http://127.0.0.1:9/v1", timeout=0.5)
    assert ok is False and models == []


def test_status_available(fake_llm, tmp_path):
    cfg, paths = make_cfg(fake_llm, tmp_path)
    mgr = LLMManager(cfg, paths)
    st = mgr.status()
    assert st["available"] is True
    assert st["backend"] == "remote"
    assert st["base_url"] == fake_llm
    assert "lazni-model" in st["models"]


def test_test_chat(fake_llm, tmp_path):
    cfg, paths = make_cfg(fake_llm, tmp_path)
    mgr = LLMManager(cfg, paths)
    result = mgr.test_chat("Zdravo")
    assert result["ok"] is True
    assert "Remi" in result["reply"]


def test_test_chat_error_on_unreachable(tmp_path):
    cfg, paths = make_cfg("http://127.0.0.1:9/v1", tmp_path)
    cfg.llm.backend = "remote"
    mgr = LLMManager(cfg, paths)
    result = mgr.test_chat("Zdravo", timeout=2)
    assert result["ok"] is False
    assert result["error"]


def test_probe_backends_contains_all(tmp_path, fake_llm):
    cfg, paths = make_cfg(fake_llm, tmp_path)
    mgr = LLMManager(cfg, paths)
    backends = mgr.probe_backends()
    assert set(backends) == {"builtin", "ollama", "lmstudio", "remote"}
    assert backends["remote"].available is True
    assert backends["builtin"].available is False  # nema binar/model


def test_start_builtin_without_binary_fails(tmp_path, monkeypatch):
    cfg = Config()
    cfg.llm.backend = "builtin"
    cfg.llm.model = "qwen3-4b-q4"
    paths = AppPaths(tmp_path)
    paths.ensure()
    mgr = LLMManager(cfg, paths)
    monkeypatch.setattr(mgr, "find_llama_server", lambda: None)
    assert mgr.start_backend(wait=False) is False
    assert "llama-server" in (mgr._last_error or "")


def test_other_backend_start_just_checks(fake_llm, tmp_path):
    cfg, paths = make_cfg(fake_llm, tmp_path)
    mgr = LLMManager(cfg, paths)
    assert mgr.start_backend(wait=True, timeout=2) is True


def test_test_chat_uses_robot_language(fake_llm, tmp_path):
    cfg, paths = make_cfg(fake_llm, tmp_path)
    cfg.robot.language = "es"
    cfg.stt.language = "es"
    cfg.tts.voice = "es_ES-davefx-medium"
    mgr = LLMManager(cfg, paths)
    result = mgr.test_chat()
    assert result["ok"] is True
    payload = LAST["payload"]
    assert "español" in payload["messages"][0]["content"]
    assert "Preséntate" in payload["messages"][1]["content"]
