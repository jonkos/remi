"""Setup wizard i roditeljski panel API (samo loopback).

Rute se montiraju u glavni FastAPI app (vidi remi_os.app); pristup sa LAN-a
blokira middleware u app.py, a ovde se dodatno ne oslanjamo na token.
"""

from __future__ import annotations

import asyncio
import io
import socket
import struct
import time
import uuid
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from .. import __version__
from ..config import ConfigError, generate_token
from ..i18n import tr
from ..hardware import detect_hardware
from ..license import LicenseError
from ..llm.catalog import MODELS, recommended_ids
from ..paths import AppPaths
from ..profiles import FREE_PROFILE_LIMIT, PRO_PROFILE_LIMIT, ProfileError
from ..robot_language import (
    ROBOT_LANGUAGES,
    get_robot_language,
    language_options,
    normalize_robot_language,
    voice_for_language,
)
from ..robots import ROBOT_PROFILES, get_robot_profile
from ..voices import VoiceError

# Audio test uzorci (id -> pcm bajtovi); mali, drzi se u memoriji.
_TEST_AUDIO: dict[str, tuple[bytes, int]] = {}
_MAX_TEST_AUDIO = 8


def detect_lan_ip() -> str:
    """LAN IP racunara (best-effort; bez slanja paketa)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        finally:
            s.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def pcm_to_wav(pcm: bytes, rate: int = 16000, channels: int = 1) -> bytes:
    data_len = len(pcm)
    header = (
        b"RIFF" + struct.pack("<I", 36 + data_len) + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * channels * 2, channels * 2, 16)
        + b"data" + struct.pack("<I", data_len)
    )
    return header + pcm


def _pairing(runtime) -> dict[str, Any]:
    cfg = runtime.config
    ip = detect_lan_ip()
    port = int(cfg.server.port)
    token = cfg.server.token
    return {
        "host": ip,
        "port": port,
        "token": token,
        "ws_url": f"ws://{ip}:{port}/ws",
        "api_base": f"http://{ip}:{port}/v1",
        "qr": f"remi://pair?host={ip}&port={port}&token={token}",
        # Link koji se skenira telefonom DOK je telefon na robotovoj Remi-Setup mreži:
        # otvara robot portal sa već popunjenim IP-om računara, portom i tokenom.
        "portal_url": f"http://192.168.4.1/?host={ip}&port={port}&token={token}",
        # Roditeljski panel na telefonu (LAN, token): QR u wizard-u vodi ovde.
        "companion_url": f"http://{ip}:{port}/companion?token={token}",
        # Simulator robota u browseru (racunar/telefon kao robot), token u URL-u.
        "sim_url": f"http://{ip}:{port}/sim?token={token}",
    }


def build_router(runtime) -> APIRouter:
    router = APIRouter()

    def _robot_lang() -> str:
        return normalize_robot_language(runtime.config.robot.language)

    def _voice_payload() -> dict[str, Any]:
        lang = _robot_lang()
        info = get_robot_language(lang)
        voice = voice_for_language(lang)
        try:
            st = runtime.voices.status(voice)
        except Exception:  # noqa: BLE001
            st = {"voice": voice, "language": lang, "active": False, "error": None,
                  "message": "", "percent": 0.0, "ready": False}
        languages = []
        for item in language_options():
            row = dict(item)
            try:
                row["voice_ready"] = bool(runtime.voices.is_ready(item["voice"]))
            except Exception:  # noqa: BLE001
                row["voice_ready"] = False
            languages.append(row)
        try:
            piper_ok = bool(runtime.engine.tts.info().get("piper"))
        except Exception:  # noqa: BLE001
            piper_ok = False
        return {
            "ok": True,
            "language": lang,
            "label": info["label"],
            "wake_word": info["wake_word"],
            "voice": st,
            "languages": languages,
            "piper": piper_ok,
        }

    def _state() -> dict[str, Any]:
        cfg = runtime.config
        hw = detect_hardware()
        rec_ids = recommended_ids(hw)
        models = []
        for m in MODELS:
            d = m.as_dict()
            d["recommended"] = (m.id == rec_ids[0]) if rec_ids else False
            d["downloaded"] = runtime.downloader.is_downloaded(m.id)
            models.append(d)
        try:
            backends = {k: v.as_dict() for k, v in runtime.llm.probe_backends().items()}
        except Exception:  # noqa: BLE001
            backends = {}
        try:
            robots = runtime.connected_robots()
        except Exception:  # noqa: BLE001
            robots = []
        try:
            tts_info = runtime.engine.tts.info()
        except Exception:  # noqa: BLE001
            tts_info = {}
        try:
            stt_obj = runtime.engine.stt
            stt_info = {
                **asdict(cfg.stt),
                "ready": bool(stt_obj.is_ready()),
                "status": stt_obj.prepare_status(),
            }
        except Exception:  # noqa: BLE001
            stt_info = {**asdict(cfg.stt), "ready": False, "status": {}}
        voice_payload = _voice_payload()
        return {
            "version": __version__,
            "setup_complete": bool(cfg.setup_complete),
            "hardware": hw.as_dict(),
            "recommended_model_ids": rec_ids,
            "models": models,
            "llm": {**runtime.llm.status(), "backends": backends},
            "tts": {**asdict(cfg.tts), "info": tts_info},
            "stt": stt_info,
            "voice": voice_payload["voice"],
            "robot_language": {
                "id": voice_payload["language"],
                "label": voice_payload["label"],
                "wake_word": voice_payload["wake_word"],
            },
            "robot_languages": voice_payload["languages"],
            "wake_word": voice_payload["wake_word"],
            "pairing": _pairing(runtime),
            "download": runtime.downloader.status(),
            "robots": robots,
            "robot_profiles": [p.as_dict() for p in ROBOT_PROFILES],
            "config": cfg.to_dict(),
            "blocked": _safe_check_blocked(runtime),
        }

    def _safe_check_blocked(runtime) -> str | None:
        try:
            return runtime.engine.check_blocked()
        except Exception:  # noqa: BLE001
            return None

    # ------------------------------------------------------------------ setup
    @router.get("/api/setup/state")
    async def setup_state():
        return await asyncio.to_thread(_state)

    @router.post("/api/setup/config")
    async def setup_config(request: Request):
        try:
            patch = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr("Neispravan JSON.", "Invalid JSON.")) from exc
        if not isinstance(patch, dict):
            raise HTTPException(status_code=400, detail=tr("Telo zahteva mora biti objekat.", "The request body must be an object."))
        # setup_complete se menja samo preko /api/setup/complete
        patch.pop("setup_complete", None)
        # robot.profile mora biti poznat iz kataloga (remi_os.robots)
        if isinstance(patch.get("robot"), dict) and "profile" in patch["robot"]:
            profile_id = str(patch["robot"].get("profile") or "").strip()
            if get_robot_profile(profile_id) is None:
                raise HTTPException(status_code=400, detail=tr(f"Nepoznat profil robota: {profile_id or '(prazno)'}", f"Unknown robot profile: {profile_id or '(empty)'}"))
        try:
            cfg = runtime.update_config(patch)
        except ConfigError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "config": cfg.to_dict()}

    @router.post("/api/setup/download-model")
    async def setup_download_model(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        model_id = str((body or {}).get("model_id") or "").strip()
        if not model_id:
            raise HTTPException(status_code=400, detail=tr("Nedostaje model_id.", "Missing model_id."))
        from ..llm.catalog import get_model
        from ..llm.downloader import DownloadError

        if get_model(model_id) is None:
            raise HTTPException(status_code=404, detail=tr(f"Nepoznat model: {model_id}", f"Unknown model: {model_id}"))
        try:
            started = runtime.downloader.start(model_id)
        except DownloadError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"ok": True, "started": bool(started), "status": runtime.downloader.status()}

    @router.get("/api/setup/download")
    async def setup_download_status():
        return runtime.downloader.status()

    @router.post("/api/setup/download-cancel")
    async def setup_download_cancel():
        runtime.downloader.cancel()
        return {"ok": True, "status": runtime.downloader.status()}

    @router.post("/api/setup/start-llm")
    async def setup_start_llm():
        ok = await asyncio.to_thread(runtime.llm.start_backend, True, 150.0)
        return {"ok": bool(ok), "status": await asyncio.to_thread(runtime.llm.status)}

    @router.get("/api/setup/voice")
    async def setup_voice_status():
        return _voice_payload()

    @router.post("/api/setup/prepare-voice")
    async def setup_prepare_voice(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        lang = _robot_lang()
        if isinstance(body, dict) and body.get("language"):
            lang = normalize_robot_language(body.get("language"), default="")
            if lang not in ROBOT_LANGUAGES:
                raise HTTPException(
                    status_code=400,
                    detail=tr(
                        f"Nepoznat jezik robota: {body.get('language')}",
                        f"Unknown robot language: {body.get('language')}",
                    ),
                )
        voice = voice_for_language(lang)
        try:
            started = await asyncio.to_thread(runtime.voices.start, voice)
        except VoiceError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        payload = _voice_payload()
        payload["started"] = bool(started)
        return payload

    @router.post("/api/setup/test-llm")
    async def setup_test_llm(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        info = get_robot_language(_robot_lang())
        prompt = (body or {}).get("prompt") or info["test_llm_prompt"]
        result = await asyncio.to_thread(runtime.llm.test_chat, str(prompt)[:2000])
        return result

    @router.get("/api/setup/stt")
    async def setup_stt_status():
        stt = runtime.engine.stt
        ready = await asyncio.to_thread(stt.is_ready)
        return {"ok": True, "model": runtime.config.stt.model, "ready": bool(ready),
                "status": stt.prepare_status()}

    @router.post("/api/setup/prepare-stt")
    async def setup_prepare_stt():
        stt = runtime.engine.stt
        started = await asyncio.to_thread(stt.start_prepare)
        return {"ok": True, "started": bool(started), "model": runtime.config.stt.model,
                "status": stt.prepare_status()}

    @router.post("/api/setup/test-tts")
    async def setup_test_tts(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        info = get_robot_language(_robot_lang())
        text = str((body or {}).get("text") or info["test_tts_text"]).strip()[:600]
        if not text:
            raise HTTPException(status_code=400, detail=tr("Tekst je prazan.", "The text is empty."))
        try:
            pcm = await asyncio.to_thread(runtime.engine.tts.synth, text)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "audio_url": "", "error": str(exc)[:300]}
        if not pcm:
            return {"ok": False, "audio_url": "", "error": tr("TTS nije proizveo zvuk (proveri Piper glas/binar).", "TTS produced no sound (check the Piper voice/binary).")}
        audio_id = uuid.uuid4().hex[:12]
        _TEST_AUDIO[audio_id] = (pcm, 16000)
        while len(_TEST_AUDIO) > _MAX_TEST_AUDIO:
            _TEST_AUDIO.pop(next(iter(_TEST_AUDIO)))
        return {"ok": True, "audio_url": f"/api/setup/audio/{audio_id}.wav", "error": ""}

    @router.get("/api/setup/audio/{name}")
    async def setup_audio(name: str):
        audio_id = name[:-4] if name.endswith(".wav") else name
        item = _TEST_AUDIO.get(audio_id)
        if item is None:
            raise HTTPException(status_code=404, detail=tr("Zvuk nije pronadjen.", "Sound not found."))
        pcm, rate = item
        return Response(content=pcm_to_wav(pcm, rate), media_type="audio/wav")

    @router.post("/api/setup/token/rotate")
    async def setup_token_rotate():
        new_token = generate_token()
        cfg = runtime.update_config({"server": {"token": new_token}})
        return {"ok": True, "token": cfg.server.token, "pairing": _pairing(runtime)}

    @router.post("/api/setup/complete")
    async def setup_complete():
        cfg = runtime.update_config({"setup_complete": True})
        return {"ok": True, "setup_complete": cfg.setup_complete}

    @router.get("/api/setup/qr.svg")
    async def setup_qr(data: str = Query(..., min_length=1, max_length=2048)):
        try:
            import qrcode
            import qrcode.image.svg

            img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage)
            svg = img.to_string(encoding="unicode")
            if isinstance(svg, bytes):
                svg = svg.decode("utf-8")
            return Response(content=svg, media_type="image/svg+xml")
        except ImportError as exc:
            raise HTTPException(status_code=501, detail=tr("QR biblioteka nije instalirana.", "The QR library is not installed.")) from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=tr(f"QR greska: {exc}", f"QR error: {exc}")) from exc

    # ------------------------------------------------------------------ profili dece
    def _profile_payload() -> dict:
        store = runtime.engine.profiles
        pro = bool(runtime.license.is_pro())
        limit = PRO_PROFILE_LIMIT if pro else FREE_PROFILE_LIMIT
        items = [
            {
                "id": p["id"],
                "name": p["name"],
                "age": p.get("age", ""),
                "created_at": p.get("created_at", ""),
            }
            for p in store.list_profiles()
        ]
        return {
            "ok": True,
            "active_id": store.active_id(),
            "limit": limit,
            "pro": pro,
            "items": items,
        }

    async def _json_object(request: Request) -> dict:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr("Neispravan JSON.", "Invalid JSON.")) from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail=tr("Telo zahteva mora biti objekat.", "The request body must be an object."))
        return payload

    async def _profiles_create(request: Request) -> dict:
        payload = await _json_object(request)
        try:
            created = runtime.engine.profiles.create(
                payload.get("name"), payload.get("age", ""),
                pro=bool(runtime.license.is_pro()),
            )
        except ProfileError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc
        out = _profile_payload()
        out["profile"] = {"id": created["id"], "name": created["name"], "age": created.get("age", "")}
        return out

    async def _profiles_select(request: Request) -> dict:
        payload = await _json_object(request)
        try:
            runtime.engine.profiles.select(str(payload.get("id") or ""))
        except ProfileError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc
        return _profile_payload()

    async def _profiles_update(request: Request) -> dict:
        payload = await _json_object(request)
        name = payload.get("name") if "name" in payload else None
        age = payload.get("age") if "age" in payload else None
        try:
            runtime.engine.profiles.update(str(payload.get("id") or ""), name=name, age=age)
        except ProfileError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc
        return _profile_payload()

    async def _profiles_delete(request: Request) -> dict:
        payload = await _json_object(request)
        pid = str(payload.get("id") or "")
        try:
            runtime.engine.profiles.delete(pid)
        except ProfileError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc
        runtime.engine.purge_profile_history(pid)
        return _profile_payload()

    # ------------------------------------------------------------------ panel
    def _parental_payload() -> dict:
        cfg = runtime.config
        usage = runtime.engine.usage_today()
        lim = int(cfg.parental.daily_limit_min or 0)
        return {
            "date": time.strftime("%Y-%m-%d"),
            "usage": usage,
            "seconds_used": usage.get("seconds", 0.0),
            "turns": usage.get("turns", 0),
            "wakes": usage.get("wakes", 0),
            "daily_limit_min": lim,
            "remaining_min": max(0.0, lim - usage.get("seconds", 0.0) / 60.0) if lim > 0 else None,
            "bedtime": {
                "start": cfg.parental.bedtime_start,
                "end": cfg.parental.bedtime_end,
            },
            "blocked": _safe_check_blocked(runtime),
            "recent": runtime.engine.recent_questions(10),
            "pairing": _pairing(runtime),
            "robots": runtime.connected_robots(),
        }

    async def _apply_parental_patch(request: Request) -> dict:
        try:
            patch = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr("Neispravan JSON.", "Invalid JSON.")) from exc
        if not isinstance(patch, dict):
            raise HTTPException(status_code=400, detail=tr("Telo zahteva mora biti objekat.", "The request body must be an object."))
        try:
            cfg = runtime.update_config({"parental": patch})
        except ConfigError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "parental": asdict(cfg.parental)}

    def _companion_ok(request: Request) -> bool:
        token = runtime.config.server.token
        if not token:
            return True
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer ") and auth[7:].strip() == token:
            return True
        return request.query_params.get("token") == token

    def _require_companion(request: Request) -> None:
        if not _companion_ok(request):
            raise HTTPException(status_code=401, detail=tr("Nedostaje ili pogresan token.", "Missing or invalid token."))

    @router.get("/api/parental/state")
    async def parental_state():
        return _parental_payload()

    @router.post("/api/parental/settings")
    async def parental_settings(request: Request):
        return await _apply_parental_patch(request)

    # Companion API: roditeljski panel sa telefona (LAN, token). Vidi docs/PROTOCOL.md.
    @router.get("/api/companion/state")
    async def companion_state(request: Request):
        _require_companion(request)
        return _parental_payload()

    @router.post("/api/companion/settings")
    async def companion_settings(request: Request):
        _require_companion(request)
        return await _apply_parental_patch(request)

    # Profili dece: loopback (/api/parental/*) i companion telefon (/api/companion/*, token)
    @router.get("/api/parental/profiles")
    async def parental_profiles():
        return _profile_payload()

    @router.post("/api/parental/profiles")
    async def parental_profiles_create(request: Request):
        return await _profiles_create(request)

    @router.post("/api/parental/profiles/select")
    async def parental_profiles_select(request: Request):
        return await _profiles_select(request)

    @router.post("/api/parental/profiles/update")
    async def parental_profiles_update(request: Request):
        return await _profiles_update(request)

    @router.post("/api/parental/profiles/delete")
    async def parental_profiles_delete(request: Request):
        return await _profiles_delete(request)

    @router.get("/api/companion/profiles")
    async def companion_profiles(request: Request):
        _require_companion(request)
        return _profile_payload()

    @router.post("/api/companion/profiles")
    async def companion_profiles_create(request: Request):
        _require_companion(request)
        return await _profiles_create(request)

    @router.post("/api/companion/profiles/select")
    async def companion_profiles_select(request: Request):
        _require_companion(request)
        return await _profiles_select(request)

    @router.post("/api/companion/profiles/update")
    async def companion_profiles_update(request: Request):
        _require_companion(request)
        return await _profiles_update(request)

    @router.post("/api/companion/profiles/delete")
    async def companion_profiles_delete(request: Request):
        _require_companion(request)
        return await _profiles_delete(request)

    # ------------------------------------------------ Pro licenca (Creem; samo loopback)
    @router.get("/api/license")
    async def license_status():
        return runtime.license.status()

    @router.post("/api/license/activate")
    async def license_activate(request: Request):
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr("Neispravan JSON.", "Invalid JSON.")) from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail=tr("Telo zahteva mora biti objekat.", "The request body must be an object."))
        key = str(payload.get("key") or "").strip()
        name = str(payload.get("instance_name") or "").strip() or None
        try:
            return await asyncio.to_thread(runtime.license.activate, key, name)
        except LicenseError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc

    @router.post("/api/license/validate")
    async def license_validate():
        try:
            return await asyncio.to_thread(runtime.license.validate, True)
        except LicenseError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc

    @router.post("/api/license/deactivate")
    async def license_deactivate():
        try:
            return await asyncio.to_thread(runtime.license.deactivate)
        except LicenseError as exc:
            raise HTTPException(status_code=exc.code, detail=str(exc)) from exc

    return router
