"""Testovi za /ws protokol (auth, wake/PCM tok, pracenje povezanih robota)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from remi_os.app import create_app
from remi_os.paths import AppPaths
from remi_os.runtime import build_runtime


@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.save(paths)
    return rt


def _wait(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_ws_rejects_bad_token(runtime):
    app = create_app(runtime)
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"hello": "remi", "token": "pogresan-token"})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4401


def test_ws_auth_and_cmd_protocol(runtime):
    calls: list[tuple[bytes, bool]] = []

    async def fake_handle(ws, pcm, history, require_wake):
        calls.append((bytes(pcm), bool(require_wake)))

    runtime.engine.handle_utterance = fake_handle
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"hello": "remi", "token": token})
            assert _wait(lambda: len(runtime.connected_robots()) == 1)
            robot = runtime.connected_robots()[0]
            assert robot["id"] and robot["connected_at"]

            # format firmware-a v4: {"cmd": "wake_start"} ...
            ws.send_json({"cmd": "wake_start"})
            ws.send_bytes(b"\x01\x00" * 100)
            ws.send_json({"cmd": "wake_end"})
            assert _wait(lambda: len(calls) >= 1)
            assert calls[0] == (b"\x01\x00" * 100, True)

            # PTT (BOOT dugme): {"end": true} bez wake reci
            ws.send_bytes(b"\x02\x00" * 50)
            ws.send_json({"end": True})
            assert _wait(lambda: len(calls) >= 2)
            assert calls[1] == (b"\x02\x00" * 50, False)

            # wake_cancel brise bafer
            ws.send_json({"cmd": "wake_start"})
            ws.send_bytes(b"\x03\x00" * 10)
            ws.send_json({"cmd": "wake_cancel"})
            ws.send_json({"cmd": "wake_end"})
            assert _wait(lambda: len(calls) >= 3)
            assert calls[2] == (b"", True)

        assert _wait(lambda: runtime.connected_robots() == [])


def test_ws_legacy_flag_protocol(runtime):
    calls: list[tuple[bytes, bool]] = []

    async def fake_handle(ws, pcm, history, require_wake):
        calls.append((bytes(pcm), bool(require_wake)))

    runtime.engine.handle_utterance = fake_handle
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"hello": "remi", "token": token})
            ws.send_json({"wake_start": True})
            ws.send_bytes(b"\x04\x00" * 20)
            ws.send_json({"wake_end": True})
            assert _wait(lambda: calls)
            assert calls[0] == (b"\x04\x00" * 20, True)


def test_ws_ignores_messages_before_auth(runtime):
    calls: list = []

    async def fake_handle(ws, pcm, history, require_wake):
        calls.append(pcm)

    runtime.engine.handle_utterance = fake_handle
    app = create_app(runtime)
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"cmd": "wake_end"})
            ws.send_bytes(b"\x05\x00" * 10)
            time.sleep(0.1)
            assert calls == []


def test_ws_text_ask(runtime):
    """Simulator/PWA: {"ask":"..."} i {"cmd":"ask","text":"..."} idu na handle_text (bez STT/wake)."""
    calls: list[str] = []

    async def fake_text(ws, text, history):
        calls.append(text)
        await ws.send_json({"cmd": "say", "text": "cujem: " + text, "emote": "happy", "speaking_ms": 500})

    runtime.engine.handle_text = fake_text
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"hello": "remi", "token": token})
            assert _wait(lambda: len(runtime.connected_robots()) == 1)
            ws.send_json({"ask": "Zdravo"})
            r = ws.receive_json()
            assert r["cmd"] == "say" and r["text"] == "cujem: Zdravo"
            ws.send_json({"cmd": "ask", "text": "Kako si?"})
            r = ws.receive_json()
            assert r["cmd"] == "say" and r["text"] == "cujem: Kako si?"
            assert _wait(lambda: calls == ["Zdravo", "Kako si?"])
            # prazan ask se ignorise
            ws.send_json({"ask": "   "})
            ws.send_json({"ping": True})
            time.sleep(0.15)
            assert calls == ["Zdravo", "Kako si?"]
