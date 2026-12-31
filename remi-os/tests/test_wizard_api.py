"""Integracioni testovi za FastAPI aplikaciju Remi OS-a (wizard/panel API)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app, is_loopback
from remi_os.paths import AppPaths
from remi_os.runtime import build_runtime


@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.save(paths)
    return rt


@pytest.fixture()
def client(runtime):
    app = create_app(runtime)
    with TestClient(app) as c:
        yield c


def test_loopback_helper():
    assert is_loopback("127.0.0.1")
    assert is_loopback("::1")
    assert is_loopback("::ffff:127.0.0.1")
    assert is_loopback("testclient")
    assert not is_loopback("192.168.1.50")
    assert not is_loopback("10.0.0.7")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    assert data["name"] == "Remi OS"
    assert data["tts"] == "none"


def test_setup_state_shape(client):
    r = client.get("/api/setup/state")
    assert r.status_code == 200
    s = r.json()
    for key in ("version", "setup_complete", "hardware", "recommended_model_ids",
                "models", "llm", "tts", "pairing", "download", "config"):
        assert key in s, key
    assert s["recommended_model_ids"]
    assert any(m["recommended"] for m in s["models"])
    assert s["pairing"]["ws_url"].endswith(f":{s['pairing']['port']}/ws")
    assert s["pairing"]["companion_url"].startswith("http://")
    assert "/companion?token=" in s["pairing"]["companion_url"]
    assert s["pairing"]["token"] == s["config"]["server"]["token"]
    assert len(s["pairing"]["token"]) >= 20
    # katalog robota za wizard (korak 5)
    ids = {p["id"] for p in s["robot_profiles"]}
    assert {"remi-esp32", "openai-compatible", "raspberry-pi"} <= ids
    assert all("steps" in p and "supported" in p for p in s["robot_profiles"])
    assert s["config"]["robot"]["profile"] == "remi-esp32"


def test_config_rejects_unknown_robot_profile(client, runtime):
    r = client.post("/api/setup/config", json={"robot": {"profile": "nema-ovog"}})
    assert r.status_code == 400
    assert runtime.config.robot.profile == "remi-esp32"
    r = client.post("/api/setup/config", json={"robot": {"profile": "openai-compatible"}})
    assert r.status_code == 200
    assert r.json()["config"]["robot"]["profile"] == "openai-compatible"
    saved = json.loads(runtime.paths.config_file.read_text(encoding="utf-8"))
    assert saved["robot"]["profile"] == "openai-compatible"


def test_config_update_persists(client, runtime):
    r = client.post("/api/setup/config", json={
        "llm": {"backend": "ollama", "model": "qwen3:4b"},
        "parental": {"daily_limit_min": 15},
    })
    assert r.status_code == 200
    assert r.json()["config"]["llm"]["backend"] == "ollama"
    saved = json.loads(runtime.paths.config_file.read_text(encoding="utf-8"))
    assert saved["llm"]["backend"] == "ollama"
    assert saved["parental"]["daily_limit_min"] == 15
    # setup_complete se ne moze postaviti preko /config
    r2 = client.post("/api/setup/config", json={"setup_complete": True})
    assert r2.status_code == 200
    assert runtime.config.setup_complete is False


def test_config_rejects_invalid(client):
    r = client.post("/api/setup/config", json={"llm": {"backend": "nesto"}})
    assert r.status_code == 400
    r = client.post("/api/setup/config", json={"parental": {"bedtime_start": "99:99"}})
    assert r.status_code == 400
    r = client.post("/api/setup/config", content="nije json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_download_endpoints(client):
    r = client.get("/api/setup/download")
    assert r.status_code == 200
    assert r.json()["active"] is False
    r = client.post("/api/setup/download-model", json={"model_id": "nema-ovog"})
    assert r.status_code == 404
    r = client.post("/api/setup/download-model", json={})
    assert r.status_code == 400


def test_token_rotate(client, runtime):
    old = runtime.config.server.token
    r = client.post("/api/setup/token/rotate")
    assert r.status_code == 200
    new = r.json()["token"]
    assert new != old and new == runtime.config.server.token
    assert r.json()["pairing"]["token"] == new


def test_complete_and_redirect(client, runtime):
    assert client.get("/", follow_redirects=False).headers["location"] == "/setup"
    r = client.post("/api/setup/complete")
    assert r.status_code == 200 and r.json()["setup_complete"] is True
    assert runtime.config.setup_complete is True
    assert client.get("/", follow_redirects=False).headers["location"] == "/panel"


def test_pages_exist(client):
    r = client.get("/setup")
    assert r.status_code == 200
    assert '<html lang="en">' in r.text
    assert "/static/app.en.js" in r.text
    assert "Welcome to Remi OS" in r.text
    r = client.get("/panel")
    assert r.status_code == 200
    assert "/static/panel.en.js" in r.text
    assert "Parent panel" in r.text
    r = client.get("/companion")
    assert r.status_code == 200
    assert "/static/panel.en.js" in r.text
    # srpska verzija ostaje dostupna preko ?lang=sr
    r = client.get("/setup?lang=sr")
    assert r.status_code == 200
    assert '<html lang="sr-Latn">' in r.text
    assert "/static/app.js" in r.text
    assert "Dobrodošli u Remi OS" in r.text
    for path in ("/static/app.js", "/static/app.en.js", "/static/panel.js",
                 "/static/panel.en.js", "/static/sim.en.js", "/static/style.css"):
        assert client.get(path).status_code == 200
    # PWA: manifest + ikone (Add to Home Screen)
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200
    assert "manifest+json" in r.headers["content-type"]
    m = r.json()
    assert m["start_url"] == "/companion"
    assert m["display"] == "standalone"
    assert m["icons"]
    for icon in m["icons"]:
        assert icon["src"].startswith("/static/")
        assert client.get(icon["src"]).status_code == 200
    for path in ("/static/icons/favicon-32.png", "/static/icons/apple-touch-icon.png"):
        assert client.get(path).status_code == 200


def test_lan_clients_cannot_reach_ui_or_api(runtime):
    app = create_app(runtime)
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        assert lan.get("/health").status_code == 200
        for path in ("/", "/setup", "/panel", "/api/setup/state",
                     "/api/setup/download", "/api/parental/state"):
            assert lan.get(path).status_code == 403, path
        assert lan.post("/api/setup/config", json={}).status_code == 403
        assert lan.post("/api/parental/settings", json={}).status_code == 403
        # /stats i /v1 nisu loopback-only, ali traze token
        assert lan.get("/stats").status_code == 403


def test_parental_endpoints(client, runtime):
    r = client.post("/api/parental/settings", json={
        "daily_limit_min": 20, "bedtime_start": "20:00", "bedtime_end": "06:30",
    })
    assert r.status_code == 200
    assert r.json()["parental"]["daily_limit_min"] == 20
    st = client.get("/api/parental/state")
    assert st.status_code == 200
    data = st.json()
    assert data["daily_limit_min"] == 20
    assert data["bedtime"] == {"start": "20:00", "end": "06:30"}
    assert "recent" in data and "robots" in data
    # neispravan unos
    r = client.post("/api/parental/settings", json={"bedtime_start": "x"})
    assert r.status_code == 400


def test_stats_requires_token(client, runtime):
    assert client.get("/stats").status_code == 403
    token = runtime.config.server.token
    assert client.get("/stats", params={"token": token}).status_code == 200


def test_qr_svg(client):
    r = client.get("/api/setup/qr.svg", params={"data": "remi://pair?host=1.2.3.4&port=8770&token=abc"})
    assert r.status_code == 200
    assert "svg" in r.headers["content-type"]
    assert "<svg" in r.text


def test_stt_prepare_endpoints(client, runtime, monkeypatch):
    stt = runtime.engine.stt
    monkeypatch.setattr(stt, "is_ready", lambda: False)
    monkeypatch.setattr(stt, "start_prepare", lambda: True)
    monkeypatch.setattr(stt, "prepare_status", lambda: {
        "active": True, "model": "small", "ready": False, "error": None, "message": "Preuzimam"})
    r = client.get("/api/setup/stt")
    assert r.status_code == 200
    data = r.json()
    assert data["ready"] is False
    assert data["status"]["active"] is True
    r = client.post("/api/setup/prepare-stt")
    assert r.status_code == 200
    assert r.json()["started"] is True
    assert r.json()["status"]["active"] is True
    state = client.get("/api/setup/state").json()
    assert state["stt"]["status"]["active"] is True
    assert state["stt"]["model"] == "small"


def test_test_tts_with_none(client):
    r = client.post("/api/setup/test-tts", json={"text": "Zdravo"})
    assert r.status_code == 200
    assert r.json()["ok"] is False


# ---------------------------------------------------------------- OpenAI proxy
def _make_fake_upstream():
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, content_type, body):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            Handler.seen_get.append(self.path)
            if self.path.split("?")[0].rstrip("/").endswith("/models"):
                self._send(200, "application/json", json.dumps({
                    "object": "list",
                    "data": [{"id": "lazni-model", "object": "model"}],
                }).encode())
            else:
                self._send(404, "application/json", b"{}")

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            Handler.seen_auth.append(self.headers.get("Authorization"))
            try:
                req = json.loads(raw or b"{}")
            except Exception:
                req = {}
            if req.get("stream"):
                sse = (
                    'data: {"id":"chatcmpl-1","object":"chat.completion.chunk",'
                    '"choices":[{"index":0,"delta":{"content":"Zdravo"},"finish_reason":null}]}\n\n'
                    'data: {"id":"chatcmpl-1","object":"chat.completion.chunk",'
                    '"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
                    'data: [DONE]\n\n'
                ).encode()
                self._send(200, "text/event-stream", sse)
                return
            body = json.dumps({
                "id": "chatcmpl-1", "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Zdravo iz lokalnog LLM-a"}, "finish_reason": "stop"}],
            }).encode()
            self._send(200, "application/json", body)

    Handler.seen_auth = []
    Handler.seen_get = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, thread, Handler


def test_openai_proxy_requires_token_and_forwards(client, runtime):
    srv, thread, handler = _make_fake_upstream()
    try:
        runtime.update_config({"llm": {
            "backend": "remote", "base_url": f"http://127.0.0.1:{srv.server_address[1]}/v1",
            "api_key": "tajni-kljuc", "model": "lazni-model",
        }})
        token = runtime.config.server.token
        payload = {"model": "lazni-model", "messages": [{"role": "user", "content": "Zdravo"}]}
        r = client.post("/v1/chat/completions", json=payload)
        assert r.status_code == 401
        r = client.post("/v1/chat/completions", json=payload,
                        headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert r.json()["choices"][0]["message"]["content"] == "Zdravo iz lokalnog LLM-a"
        # ka LLM backendu ide njegov kljuc, ne token robota
        assert handler.seen_auth and handler.seen_auth[-1] == "Bearer tajni-kljuc"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def test_openai_proxy_streaming_and_models(client, runtime):
    """GET /v1/models i stream: true (SSE) prolaze kroz proxy, uz token."""
    srv, thread, handler = _make_fake_upstream()
    try:
        runtime.update_config({"llm": {
            "backend": "remote", "base_url": f"http://127.0.0.1:{srv.server_address[1]}/v1",
            "api_key": "tajni-kljuc", "model": "lazni-model",
        }})
        token = runtime.config.server.token
        h = {"Authorization": f"Bearer {token}"}
        assert client.get("/v1/models").status_code == 401
        r = client.get("/v1/models", headers=h)
        assert r.status_code == 200
        assert r.json()["data"][0]["id"] == "lazni-model"
        assert handler.seen_get and handler.seen_get[-1].endswith("/models")

        r = client.post("/v1/chat/completions", headers=h, json={
            "model": "lazni-model", "stream": True,
            "messages": [{"role": "user", "content": "Zdravo"}]})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert "Zdravo" in r.text and "data: [DONE]" in r.text
        assert handler.seen_auth and handler.seen_auth[-1] == "Bearer tajni-kljuc"
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


def test_companion_panel_from_lan_with_token(runtime):
    """Telefon u LAN-u: /companion je dostupan, /api/companion/* traži token; ostalo ostaje loopback."""
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        # stranica panela je dostupna sa LAN-a (token se unosi kroz QR/URL)
        assert lan.get("/companion").status_code == 200
        # simulator robota u browseru je klijentska stranica (token traži tek /ws)
        assert lan.get("/sim").status_code == 200
        # menadžment UI/API i dalje nije dostupan sa LAN-a
        assert lan.get("/setup").status_code == 403
        assert lan.get("/panel").status_code == 403
        assert lan.get("/api/setup/state").status_code == 403
        assert lan.get("/api/parental/state").status_code == 403
        # companion API bez tokena -> 401 (ne 403)
        assert lan.get("/api/companion/state").status_code == 401
        assert lan.post("/api/companion/settings", json={"daily_limit_min": 10}).status_code == 401
        assert lan.get("/api/companion/state", params={"token": "pogresan"}).status_code == 401
        # ispravan Bearer token
        h = {"Authorization": f"Bearer {token}"}
        r = lan.get("/api/companion/state", headers=h)
        assert r.status_code == 200
        data = r.json()
        for key in ("usage", "daily_limit_min", "bedtime", "recent", "pairing", "robots"):
            assert key in data
        # upis roditeljskih podešavanja sa telefona
        r = lan.post("/api/companion/settings", headers=h, json={
            "daily_limit_min": 15, "bedtime_start": "20:30", "bedtime_end": "06:30"})
        assert r.status_code == 200
        assert runtime.config.parental.daily_limit_min == 15
        assert runtime.config.parental.bedtime_start == "20:30"
        # query token radi (npr. za jednostavne klijente)
        assert lan.get("/api/companion/state", params={"token": token}).status_code == 200
        # validacija ostaje ista
        assert lan.post("/api/companion/settings", headers=h, json={"bedtime_start": "99:99"}).status_code == 400
        # rotacija tokena važi i za companion API
        new_token = "novi-token-1234567890"
        runtime.update_config({"server": {"token": new_token}})
        assert lan.get("/api/companion/state", headers=h).status_code == 401
        assert lan.get("/api/companion/state", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200


def test_sim_page_and_pairing_sim_url(client):
    r = client.get("/sim")
    assert r.status_code == 200
    assert "sim.en.js" in r.text
    assert "Robot simulator" in r.text
    r = client.get("/sim?lang=sr")
    assert r.status_code == 200
    assert "sim.js" in r.text and "sim.en.js" not in r.text
    assert "Simulator robota" in r.text
    state = client.get("/api/setup/state").json()
    pairing = state["pairing"]
    assert "/sim?token=" in pairing["sim_url"]
    assert pairing["token"] in pairing["sim_url"]
    profiles = {p["id"]: p for p in state["robot_profiles"]}
    assert profiles["pc-audio"]["supported"] is True
    assert profiles["phone-pwa"]["supported"] is True
