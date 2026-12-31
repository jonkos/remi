#!/usr/bin/env python3
"""Runtime API smoke za Remi OS server (stdlib only, bez zavisnosti).

Koristi se u CI-ju nad svežim (frozen) serverom:
    python scripts/api_smoke.py --base-url http://127.0.0.1:8797

Proverava: /health, /setup, /api/setup/state, PWA manifest, test-tts (Piper),
OpenAI Audio API (/v1/audio/speech wav+mp3, multipart /v1/audio/transcriptions),
companion API sa tokenom i 401 bez tokena.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid


def _request(base: str, path: str, method: str = "GET", body: bytes | None = None,
             headers: dict | None = None, timeout: float = 120.0) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(base + path, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def _json(base: str, path: str, method: str = "GET", payload: dict | None = None,
          headers: dict | None = None, timeout: float = 120.0) -> tuple[int, object]:
    hdrs = dict(headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    status, _hdrs, data = _request(base, path, method, body, hdrs, timeout)
    try:
        return status, json.loads(data.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return status, data.decode("utf-8", "replace")


def wait_health(base: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            status, data = _json(base, "/health", timeout=5)
            if status == 200 and isinstance(data, dict) and data.get("ok"):
                return data
            last = f"status={status}"
        except Exception as exc:  # noqa: BLE001
            last = repr(exc)[:160]
        time.sleep(0.5)
    raise SystemExit(f"Server nije podigao /health na {base} ({last})")


def run_smoke(base: str) -> None:
    base = base.rstrip("/")
    health = wait_health(base)
    print(f"health: {health.get('name')} {health.get('version')} backend={health.get('backend')}")

    status, _h, body = _request(base, "/setup")
    assert status == 200 and len(body) > 500, f"/setup status={status} len={len(body)}"

    status, state = _json(base, "/api/setup/state", timeout=60)
    assert status == 200 and isinstance(state, dict), f"/api/setup/state status={status}"
    profiles = state.get("robot_profiles") or []
    models = state.get("models") or []
    token = (state.get("pairing") or {}).get("token") or ""
    print(f"state: profiles={len(profiles)} models={len(models)} token_len={len(token)}")
    assert len(profiles) >= 5 and len(models) >= 1 and len(token) >= 16

    status, manifest = _json(base, "/manifest.webmanifest")
    assert status == 200 and isinstance(manifest, dict), f"manifest status={status}"
    print(f"manifest start_url: {manifest.get('start_url')}")
    assert manifest.get("start_url") == "/companion"

    # Piper TTS preko setup API-ja
    status, _cfg = _json(base, "/api/setup/config", "POST", {"tts": {"engine": "piper"}})
    assert status == 200, f"setup/config status={status}"
    status, tts = _json(base, "/api/setup/test-tts", "POST", {"text": "Zdravo, ja sam Remi."}, timeout=120)
    assert status == 200 and isinstance(tts, dict) and tts.get("ok"), f"test-tts: {status} {tts}"
    status, _h, wav = _request(base, str(tts.get("audio_url")), timeout=60)
    print(f"test-tts: ok, wav={len(wav)} bytes")
    assert status == 200 and len(wav) > 1000

    auth = {"Authorization": f"Bearer {token}"}
    # bez tokena -> 401
    status, _ = _json(base, "/v1/audio/speech", "POST", {"input": "x"})
    assert status == 401, f"speech bez tokena status={status}"

    # wav (bez ffmpeg-a)
    status, _h, wav = _request(
        base, "/v1/audio/speech", "POST",
        json.dumps({"input": "Zdravo", "response_format": "wav"}).encode(),
        {**auth, "Content-Type": "application/json"},
    )
    print(f"audio speech wav: status={status} bytes={len(wav)}")
    assert status == 200 and wav[:4] == b"RIFF" and len(wav) > 1000

    # mp3 (preko spakovanog ffmpeg-a)
    status, _h, mp3 = _request(
        base, "/v1/audio/speech", "POST",
        json.dumps({"input": "Zdravo", "response_format": "mp3"}).encode(),
        {**auth, "Content-Type": "application/json"},
    )
    print(f"audio speech mp3: status={status} bytes={len(mp3)}")
    assert status == 200 and len(mp3) > 500, f"mp3 failed (ffmpeg u paketu?): {status} {len(mp3)}"
    assert mp3[:3] == b"ID3" or mp3[:1] == b"\xff", "mp3 nema ID3/MPEG header"

    # multipart parsiranje bez fajla -> 400 (dokaz da je python-multipart u paketu)
    boundary = "----remi" + uuid.uuid4().hex
    mp_body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="language"\r\n\r\n'
        "sr\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    status, _h, tr_body = _request(
        base, "/v1/audio/transcriptions", "POST", mp_body,
        {**auth, "Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    print(f"transcriptions bez fajla: status={status}")
    assert status == 400, f"ocekivan 400 za transcriptions bez fajla, dobijen {status}: {tr_body[:200]!r}"

    # companion API tokenom
    status, comp = _json(base, "/api/companion/state", headers=auth, timeout=30)
    assert status == 200 and isinstance(comp, dict), f"companion status={status}"
    print(f"companion: limit={comp.get('daily_limit_min')} recent={len(comp.get('recent') or [])}")
    status, _ = _json(base, "/api/companion/state", timeout=30)
    assert status == 401, f"companion bez tokena status={status}"

    print("API SMOKE OK")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Remi OS runtime API smoke")
    ap.add_argument("--base-url", default="http://127.0.0.1:8770")
    args = ap.parse_args(argv)
    run_smoke(args.base_url)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"API SMOKE FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
