"""FastAPI aplikacija Remi OS-a: wizard/panel + robot WS + OpenAI proxy."""

from __future__ import annotations

import asyncio
import io
import os
import subprocess
import threading
import wave
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles

from . import __version__
from .discovery import Advertiser
from .i18n import current_language, normalize_language, reset_language, set_language, tr
from .paths import package_dir
from .tts import find_ffmpeg
from .wizard.routes import build_router

STATIC_DIR = package_dir() / "wizard" / "static"
MANAGEMENT_UI_PATHS = ("/", "/setup", "/panel")

PCM_SAMPLE_RATE = 16000


def pcm_to_wav(pcm: bytes, rate: int = PCM_SAMPLE_RATE, channels: int = 1, sampwidth: int = 2) -> bytes:
    """16 kHz s16le mono PCM -> WAV (RIFF) za OpenAI /v1/audio/speech."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sampwidth)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return buf.getvalue()


def pcm_to_mp3(pcm: bytes, ffmpeg: str, rate: int = PCM_SAMPLE_RATE) -> bytes:
    """16 kHz s16le mono PCM -> MP3 preko ffmpeg-a (ako je dostupan)."""
    proc = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "pipe:0",
            "-f", "mp3", "pipe:1",
        ],
        input=pcm,
        capture_output=True,
        timeout=60,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0 or not proc.stdout:
        err = proc.stderr.decode("utf-8", "replace").strip()[:200]
        raise RuntimeError(f"ffmpeg mp3 greska: {err or proc.returncode}")
    return proc.stdout


def is_loopback(host: str | None) -> bool:
    """Da li je klijent sa istog racunara (UI/wizard/panel sme samo loopback)."""
    if not host:
        return True
    h = host.strip().lower()
    if h in ("localhost", "testclient"):
        return True
    if h.startswith("::ffff:"):
        h = h[7:]
    return h in ("127.0.0.1", "::1")


def _request_token_ok(request: Request, token: str) -> bool:
    if not token:
        return True
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and auth[7:].strip() == token:
        return True
    return request.query_params.get("token") == token


def _client_host(request: Request) -> str | None:
    return request.client.host if request.client is not None else None


def create_app(runtime) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Pri startu: ako je setup zavrsen, podigni LLM u pozadini i zagrej TTS kes.
        if runtime.config.setup_complete and runtime.config.llm.backend == "builtin":
            runtime.start_llm_async()
        threading.Thread(target=_safe_warm, args=(runtime,), daemon=True, name="remi-tts-warm").start()
        threading.Thread(target=_safe_license_check, args=(runtime,), daemon=True,
                         name="remi-license-check").start()
        mDNS_env = os.environ.get("REMI_OS_MDNS", "1").strip().lower()
        advertiser = Advertiser(
            int(runtime.config.server.port),
            enabled=mDNS_env not in ("0", "false", "no", "off", ""),
        )
        try:
            advertiser.start()
        except Exception:  # noqa: BLE001 - mDNS je opcion
            advertiser = None
        try:
            yield
        finally:
            if advertiser is not None:
                advertiser.stop()
            runtime.shutdown()

    app = FastAPI(title="Remi OS", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def language_and_loopback_guard(request: Request, call_next):
        # Jezik zahteva: ?lang= > X-Remi-Lang header > config.language (podrazumevano en).
        lang = (
            normalize_language(request.query_params.get("lang"))
            or normalize_language(request.headers.get("x-remi-lang"))
            or normalize_language(runtime.config.language)
            or "en"
        )
        token = set_language(lang)
        try:
            path = request.url.path
            # /companion i /api/companion/* su namenjeni telefonu u LAN-u; tamo token proveravaju rute.
            companion_api = path.startswith("/api/companion/")
            protected = (path.startswith("/api/") and not companion_api) or path in MANAGEMENT_UI_PATHS
            if protected and not is_loopback(_client_host(request)):
                return Response(
                    content=tr("Dozvoljeno samo sa ovog racunara.", "Allowed only from this computer."),
                    status_code=403,
                    media_type="text/plain",
                )
            return await call_next(request)
        finally:
            reset_language(token)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/manifest.webmanifest")
    async def manifest_webmanifest():
        f = STATIC_DIR / "manifest.webmanifest"
        if not f.exists():
            raise HTTPException(
                status_code=404,
                detail=tr("Manifest nije instaliran.", "Manifest is not installed."),
            )
        import json as _json

        try:
            data = _json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return FileResponse(str(f), media_type="application/manifest+json")
        if current_language() == "en":
            data["description"] = "Local brain for a kids' robot - setup and parent panel."
            data["lang"] = "en"
        return Response(
            content=_json.dumps(data, ensure_ascii=False),
            media_type="application/manifest+json",
        )

    app.include_router(build_router(runtime))

    from .ws_routes import register_ws_routes

    register_ws_routes(app, runtime.engine, token_provider=lambda: runtime.config.server.token)

    # ------------------------------------------------------------ UI stranice
    @app.get("/")
    async def index():
        target = "/panel" if runtime.config.setup_complete else "/setup"
        return RedirectResponse(target, status_code=307)

    def _ui_file(stem: str):
        """Vrati HTML fajl za izabrani jezik (``stem.en.html`` ili ``stem.html``)."""
        if current_language() == "en":
            en = STATIC_DIR / f"{stem}.en.html"
            if en.exists():
                return en
        return STATIC_DIR / f"{stem}.html"

    @app.get("/setup")
    async def setup_page():
        f = _ui_file("index")
        if not f.exists():
            raise HTTPException(
                status_code=404,
                detail=tr("Wizard UI nije instaliran.", "The wizard UI is not installed."),
            )
        return FileResponse(str(f), media_type="text/html; charset=utf-8")

    @app.get("/panel")
    async def panel_page():
        f = _ui_file("panel")
        if not f.exists():
            raise HTTPException(
                status_code=404,
                detail=tr("Panel UI nije instaliran.", "The panel UI is not installed."),
            )
        return FileResponse(str(f), media_type="text/html; charset=utf-8")

    @app.get("/companion")
    async def companion_page():
        # Roditeljski panel za telefon u LAN-u (token); ista HTML stranica kao /panel.
        f = _ui_file("panel")
        if not f.exists():
            raise HTTPException(
                status_code=404,
                detail=tr("Panel UI nije instaliran.", "The panel UI is not installed."),
            )
        return FileResponse(str(f), media_type="text/html; charset=utf-8")

    @app.get("/sim")
    async def sim_page():
        # Simulator robota u browseru (racunar/telefon kao robot): WS + tekst/mikrofon.
        # Nije zasticeno loopback-om kao /setup i /panel jer je to klijentska stranica;
        # pristup na /ws i dalje trazi server token (iz ?token= ili unosa u stranici).
        f = _ui_file("sim")
        if not f.exists():
            raise HTTPException(
                status_code=404,
                detail=tr("Simulator UI nije instaliran.", "The simulator UI is not installed."),
            )
        return FileResponse(str(f), media_type="text/html; charset=utf-8")

    # ------------------------------------------------------------ health/stats
    @app.get("/health")
    async def health():
        cfg = runtime.config
        return {
            "ok": True,
            "name": "Remi OS",
            "version": __version__,
            "setup_complete": bool(cfg.setup_complete),
            "llm": bool(runtime.llm.effective_base_url()),
            "backend": cfg.llm.backend,
            "model": cfg.llm.model,
            "tts": cfg.tts.engine,
        }

    @app.get("/stats")
    async def stats(token: str = ""):
        current = runtime.config.server.token
        if current and token != current:
            raise HTTPException(status_code=403, detail=tr("Nedostaje ili pogresan token", "Missing or invalid token"))
        cfg = runtime.config
        usage = runtime.engine.usage_today()
        lim = int(cfg.parental.daily_limit_min or 0)
        return {
            "date": runtime.engine.today(),
            "seconds_used": usage.get("seconds", 0.0),
            "turns": usage.get("turns", 0),
            "wakes": usage.get("wakes", 0),
            "daily_limit_min": lim,
            "remaining_min": max(0.0, lim - usage.get("seconds", 0.0) / 60.0) if lim > 0 else None,
            "bedtime": {"start": cfg.parental.bedtime_start, "end": cfg.parental.bedtime_end},
            "blocked": runtime.engine.check_blocked(),
            "recent": runtime.engine.recent_questions(10),
        }

    # -------------------------------------------------- OpenAI Audio API (adapter)
    # Neki gotovi roboti/firmware-i koriste OpenAI Whisper/TTS API umesto naseg
    # WebSocket protokola; ove rute rade lokalno (faster-whisper / Piper), sa istim
    # tokenom kao /v1 proxy. Kao i /v1, sirove su: bez persone i roditeljskog rezima.
    @app.post("/v1/audio/transcriptions")
    async def openai_transcriptions(request: Request):
        """OpenAI Whisper-kompatibilno: multipart 'file' (wav/mp3/m4a/ogg...) -> {"text": ...}."""
        if not _request_token_ok(request, runtime.config.server.token):
            raise HTTPException(status_code=401, detail=tr("Nedostaje ili pogresan token", "Missing or invalid token"))
        try:
            form = await request.form()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr(f"Neispravan multipart zahtev: {exc}", f"Invalid multipart request: {exc}")) from exc
        upload = form.get("file")
        if upload is None:
            raise HTTPException(status_code=400, detail=tr("Nedostaje polje 'file'", "Missing 'file' field"))
        if hasattr(upload, "read"):
            data = await upload.read()
        else:
            data = bytes(upload or b"")
        if not data:
            raise HTTPException(status_code=400, detail=tr("Prazan audio fajl", "Empty audio file"))
        if not runtime.engine.stt.available():
            raise HTTPException(status_code=503, detail=tr("STT nije instaliran (pip install 'remi-os[stt]')", "STT is not installed (pip install 'remi-os[stt]')"))
        language = str(form.get("language") or "").strip() or None
        try:
            text = await asyncio.to_thread(runtime.engine.stt.transcribe_file, data, language)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=tr(f"STT greska: {exc}", f"STT error: {exc}")) from exc
        fmt = str(form.get("response_format") or "json").strip().lower()
        if fmt == "text":
            return PlainTextResponse(text)
        if fmt != "json":
            raise HTTPException(status_code=400, detail=tr("response_format mora biti json ili text", "response_format must be json or text"))
        return {"text": text}

    @app.post("/v1/audio/speech")
    async def openai_speech(request: Request):
        """OpenAI TTS-kompatibilno: {"input": "...", "response_format": "wav|pcm|mp3"} -> audio."""
        if not _request_token_ok(request, runtime.config.server.token):
            raise HTTPException(status_code=401, detail=tr("Nedostaje ili pogresan token", "Missing or invalid token"))
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=tr("Neispravan JSON", "Invalid JSON")) from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail=tr("Ocekuje se JSON objekat", "Expected a JSON object"))
        text = str(payload.get("input") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail=tr("Nedostaje polje 'input'", "Missing 'input' field"))
        if len(text) > 4096:
            raise HTTPException(status_code=400, detail=tr("Polje 'input' je predugo (max 4096 znakova)", "The 'input' field is too long (max 4096 characters)"))
        fmt = str(payload.get("response_format") or "wav").strip().lower()
        if fmt not in ("wav", "pcm", "mp3"):
            raise HTTPException(status_code=400, detail=tr("response_format mora biti wav, pcm ili mp3", "response_format must be wav, pcm or mp3"))
        pcm = await asyncio.to_thread(runtime.engine.tts.synth, text)
        if not pcm:
            raise HTTPException(status_code=503, detail=tr("TTS nije dostupan (proveri glas/engine u wizard-u)", "TTS is not available (check the voice/engine in the wizard)"))
        if fmt == "pcm":
            return Response(content=pcm, media_type="audio/pcm")
        if fmt == "wav":
            return Response(content=pcm_to_wav(pcm), media_type="audio/wav")
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise HTTPException(
                status_code=503,
                detail=tr("mp3 zahteva ffmpeg; koristi response_format 'wav' ili 'pcm'", "mp3 requires ffmpeg; use response_format 'wav' or 'pcm'"),
            )
        try:
            mp3 = await asyncio.to_thread(pcm_to_mp3, pcm, ffmpeg)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=tr(f"MP3 konverzija nije uspela: {exc}", f"MP3 conversion failed: {exc}")) from exc
        return Response(content=mp3, media_type="audio/mpeg")

    # ------------------------------------------------------------ OpenAI proxy
    @app.api_route("/v1/{path:path}", methods=["GET", "POST"])
    async def openai_proxy(path: str, request: Request):
        """OpenAI-kompatibilni proxy za gotove robote (LAN, token)."""
        if not _request_token_ok(request, runtime.config.server.token):
            raise HTTPException(status_code=401, detail=tr("Nedostaje ili pogresan token", "Missing or invalid token"))
        base = runtime.llm.effective_base_url().rstrip("/")
        if not base:
            raise HTTPException(status_code=503, detail=tr("LLM backend nije podesen", "LLM backend is not configured"))
        url = f"{base}/{path}"
        query = request.url.query
        if query:
            url = f"{url}?{query}"
        headers: dict[str, str] = {"authorization": f"Bearer {runtime.llm.effective_api_key()}"}
        for name in ("content-type", "accept"):
            if request.headers.get(name):
                headers[name] = request.headers[name]
        body = await request.body()
        client = httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=10.0))
        upstream_req = client.build_request(request.method, url, headers=headers, content=body or None)
        try:
            upstream = await client.send(upstream_req, stream=True)
        except Exception as exc:  # noqa: BLE001
            await client.aclose()
            raise HTTPException(status_code=502, detail=tr(f"LLM nedostupan: {exc}", f"LLM unavailable: {exc}")) from exc

        async def _stream():
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await upstream.aclose()
                await client.aclose()

        passthrough = {}
        for name in ("content-type", "cache-control"):
            if name in upstream.headers:
                passthrough[name] = upstream.headers[name]
        return StreamingResponse(
            _stream(), status_code=upstream.status_code, headers=passthrough,
            media_type=upstream.headers.get("content-type"),
        )

    return app


def _safe_warm(runtime) -> None:
    try:
        runtime.engine.warm()
    except Exception:  # noqa: BLE001
        pass


def _safe_license_check(runtime) -> None:
    """Pri startu tiho osvezi Pro licencu ako je kljuc unet (ne blokira start)."""
    set_language(runtime.config.language)
    try:
        if runtime.license.status().get("state") != "none":
            runtime.license.validate()
    except Exception:  # noqa: BLE001
        pass
