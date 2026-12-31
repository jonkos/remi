"""WebSocket ruta /ws za Remi robote (protokol identican legacy serveru)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

# Povezani roboti: conn_id -> info (za wizard/panel)
CONNECTED: dict[str, dict[str, Any]] = {}


def connected_robots() -> list[dict]:
    return [dict(v) for v in CONNECTED.values()]


def register_ws_routes(app: FastAPI, engine, token_provider: Callable[[], str]) -> None:
    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        await ws.accept()
        authed = False
        history: list[dict] = []
        pcm = bytearray()
        conn_id = str(id(ws))
        print("[ws] novo: konekcija")

        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break

                if "text" in msg and msg["text"]:
                    try:
                        data = json.loads(msg["text"])
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(data, dict):
                        continue

                    if data.get("hello") == "remi":
                        expected = token_provider() or ""
                        if expected and data.get("token") != expected:
                            await ws.close(code=4401)
                            break
                        authed = True
                        CONNECTED[conn_id] = {
                            "id": conn_id,
                            "remote": str(ws.client) if ws.client is not None else "",
                            "connected_at": datetime.now(timezone.utc).isoformat(),
                        }
                        print("[ws] REMI autentikovan")
                        continue

                    if not authed:
                        continue

                    # Firmware v4 salje {"cmd":"wake_start"|"wake_end"|...}, stariji
                    # klijenti {"wake_start":true}; prihvatamo oba oblika.
                    cmd = data.get("cmd") if isinstance(data.get("cmd"), str) else ""
                    wake_start = bool(data.get("wake_start")) or cmd == "wake_start"
                    wake_cancel = bool(data.get("wake_cancel")) or cmd == "wake_cancel"
                    wake_end = bool(data.get("wake_end")) or cmd == "wake_end"
                    end = bool(data.get("end")) or cmd == "end"
                    reset = bool(data.get("reset")) or cmd == "reset"

                    if wake_start or wake_cancel:
                        pcm.clear()
                        continue
                    if wake_end:
                        await engine.handle_utterance(ws, bytes(pcm), history, require_wake=True)
                        pcm.clear()
                        continue
                    if end:
                        await engine.handle_utterance(ws, bytes(pcm), history, require_wake=False)
                        pcm.clear()
                        continue
                    if reset:
                        history.clear()
                        pcm.clear()
                        continue
                    # Tekstualni unos (PWA /sim, telefon, test klijenti): {"ask":"..."}
                    # ili {"cmd":"ask","text":"..."}; preskace STT i wake rec.
                    ask = data.get("ask")
                    if not isinstance(ask, str) and cmd == "ask":
                        ask = data.get("text")
                    if isinstance(ask, str) and ask.strip():
                        await engine.handle_text(ws, ask, history)
                    continue

                if "bytes" in msg and msg["bytes"] and authed:
                    if len(pcm) < 16000 * 2 * 20:
                        pcm.extend(msg["bytes"])
        except WebSocketDisconnect:
            pass
        except Exception as exc:  # noqa: BLE001
            print("[ws] greska:", repr(exc)[:200])
        finally:
            CONNECTED.pop(conn_id, None)
            print("[ws] REMI diskonektovan")
