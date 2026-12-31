#!/usr/bin/env python3
"""Snimi kratki demo video Remi OS-a (stvarni screen recording + Piper naracija).

Pokretanje (iz remi-os/ ili bilo gde):
    python scripts/record_demo.py
    python scripts/record_demo.py --out ../site/demo/remi-os-demo.mp4 --browser /usr/bin/chromium

Zahteva: Chromium/Chrome/Edge, ffmpeg, Python paket `websockets` (dolazi uz uvicorn[standard]);
opciono srpski Piper glas za naraciju (--voice-dir, REMI_PIPER_VOICE_DIR ili
~/remi-workspace/piper). Bez glasa snima nemi video.

Skript sam podize:
- lazni OpenAI-kompatibilni LLM server (SSE streaming odgovori za demo),
- Remi OS server na svezem REMI_OS_HOME (setup_complete=False),
- headless browser sa CDP screencast-om (1280x720): prolazi wizard, simulator (/sim),
  companion panel; ubacuje uvodnu/odjavnu slajd kartu; sklapa MP4 (H.264/AAC) + poster.

Napomena: automatska Piper naracija (bez --no-voice) nije dovoljno dobra za finalni video;
preporuceno je --no-voice pa ljudski glas/titlovi u montazi (vidi docs/VIDEO.md).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # repo root
DEFAULT_OUT = ROOT / "site" / "demo" / "remi-os-demo.mp4"
DEFAULT_POSTER = ROOT / "site" / "demo" / "remi-os-demo-poster.jpg"
WIDTH, HEIGHT = 1280, 720
RATE = 16000

NARRATION = [
    "Remi OS je lokalni mozak za dečjeg robota — sve na tvom računaru, bez oblaka.",
    "Preuzmeš jedan paket za Vindous, Linuks ili Raspberi Paj, i pokreneš instalaciju.",
    "Otvori se čarobnjak: izabereš model — ugrađeni, Olama ili drugi server — i proveriš vezu.",
    "Testiraš mozak, prihvatiš pravila, i dobiješ kju-ar kod, panel na telefonu i simulator.",
    "Bez robota? Otvori simulator: kucaj ili pričaj u mikrofon, a Remi odgovara kao pravi robot.",
    "Roditeljski panel pokazuje upotrebu, poslednje razgovore, dnevni limit i tiho vreme.",
    "Remi OS — uputstvo i demo na sajtu. Otvoreno, lokalno i privatno.",
]


# --------------------------------------------------------------------------- utils
def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def find_browser(explicit: str = "") -> str | None:
    if explicit and os.path.isfile(explicit):
        return explicit
    env = os.environ.get("REMI_BROWSER", "").strip()
    if env and os.path.isfile(env):
        return env
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                 "microsoft-edge", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    candidates = []
    if sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    if sys.platform == "win32":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(pf86, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf, r"Google\Chrome\Application\chrome.exe"),
            os.path.join(local, r"Google\Chrome\Application\chrome.exe"),
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def find_voice_dir(arg: str = "") -> Path | None:
    cands: list[Path] = []
    if arg:
        cands.append(Path(arg))
    env = os.environ.get("REMI_PIPER_VOICE_DIR", "").strip()
    if env:
        cands.append(Path(env))
    cands.append(Path.home() / "remi-workspace" / "piper")
    for c in cands:
        if (c / "sr_RS-serbski_institut-medium.onnx").is_file():
            return c
    return None


def http_json(url: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json"} if payload is not None else {},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


# --------------------------------------------------------------------------- fake LLM
class FakeLLM(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass

    def _json(self, obj: dict, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            self._json({"object": "list", "data": [{"id": "demo-model", "object": "model"}]})
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw or b"{}")
        except Exception:  # noqa: BLE001
            payload = {}
        if not self.path.startswith("/v1/chat/completions"):
            self.send_error(404)
            return
        user = ""
        for m in reversed(payload.get("messages") or []):
            if m.get("role") == "user":
                user = str(m.get("content") or "")
                break
        if payload.get("stream"):
            low = user.lower()
            if "zmaj" in low:
                reply = ("<emote:happy> Bio jednom jedan mali zmaj koji je voleo da čita knjige. "
                         "Svako veče je čitao po jednu bajku, a onda bi zajedno gledali zvezde.")
            elif "kako" in low or "zdravo" in low:
                reply = "<emote:happy> Zdravo! Ja sam Remi, tvoj mali robot drug. Kako mogu da ti pomognem?"
            else:
                reply = ("<emote:happy> Ćao! Ja sam Remi. Volim da pričam bajke, pomažem oko "
                         "domaćih zadataka i odgovaram na pitanja.")
            words = reply.split(" ")
            pieces: list[str] = []
            cur = ""
            for w in words:
                cand = (cur + " " + w) if cur else w
                if len(cand) > 15 and cur:
                    pieces.append(cur + " ")
                    cur = w
                else:
                    cur = cand
            if cur:
                pieces.append(cur)
            time.sleep(0.7)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            model = str(payload.get("model") or "demo-model")
            for i, piece in enumerate(pieces):
                delta = {"role": "assistant", "content": piece} if i == 0 else {"content": piece}
                chunk = {
                    "id": "chatcmpl-demo", "object": "chat.completion.chunk",
                    "created": int(time.time()), "model": model,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
                }
                self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.07)
            stop = {
                "id": "chatcmpl-demo", "object": "chat.completion.chunk",
                "created": int(time.time()), "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
            self.wfile.write(f"data: {json.dumps(stop, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return
        reply = "Zdravo! Ja sam Remi, tvoj mali robot drug."
        self._json({
            "id": "chatcmpl-demo", "object": "chat.completion", "created": int(time.time()),
            "model": str(payload.get("model") or "demo-model"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 11, "total_tokens": 23},
        })


# --------------------------------------------------------------------------- slides
def slide_intro_html() -> str:
    return """<!doctype html><html lang="sr"><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;overflow:hidden}
body{background:radial-gradient(circle at 22% 14%,#1d2a44 0%,#10131a 56%,#0a0c11 100%);
 color:#eef1f7;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;display:flex;align-items:center;justify-content:center}
.wrap{max-width:1080px;padding:0 56px;display:flex;gap:54px;align-items:center}
.face{width:206px;height:206px;flex:0 0 206px;border-radius:52px;background:linear-gradient(145deg,#232c40,#141925);
 border:2px solid #2c3750;box-shadow:0 0 90px rgba(255,213,74,.14),inset 0 0 42px rgba(0,0,0,.35);
 display:flex;align-items:center;justify-content:center;font-size:118px}
h1{font-size:78px;margin:0 0 8px;letter-spacing:-1px;line-height:1.05}
h1 span{color:#ffd54a}
.tag{font-size:28px;color:#c8d2e6;margin:0 0 24px}
.pills span{display:inline-block;background:#1d2536;border:1px solid #2c3750;color:#9fd9e3;
 border-radius:999px;padding:8px 16px;font-size:17px;margin:0 8px 8px 0}
.small{color:#8a96ad;font-size:17px;margin-top:14px}
</style></head><body><div class="wrap"><div class="face">🙂</div><div>
<h1>Remi <span>OS</span></h1>
<p class="tag">Local brain for a kids' robot</p>
<div class="pills"><span>Windows</span><span>Linux</span><span>Raspberry Pi</span><span>Simulator u browseru</span></div>
<p class="small">Bez oblaka · bez naloga · open source</p>
</div></div></body></html>"""


def slide_install_html() -> str:
    def card(title: str, file: str, sub: str, cmds: list[str]) -> str:
        cmd_html = "".join(f"<code>{c}</code>" for c in cmds)
        return (f"<div class='card'><h3>{title}</h3><div class='file'>{file}</div>"
                f"<div class='sub'>{sub}</div><div class='cmds'>{cmd_html}</div></div>")
    cards = "".join([
        card("Windows 10/11", "RemiOS-Setup.exe", "preuzmi → pokreni → dalje",
             ["wizard otvara u browseru"]),
        card("Linux x64", "RemiOS-linux-x64.tar.gz", "bez Pythona",
             ["tar xzf RemiOS-linux-x64.tar.gz", "./RemiOS/install-service.sh"]),
        card("Raspberry Pi 4/5", "RemiOS-linux-arm64.tar.gz", "64-bit RPi OS Trixie",
             ["tar xzf RemiOS-linux-arm64.tar.gz", "./RemiOS/install-service.sh"]),
    ])
    return f"""<!doctype html><html lang="sr"><head><meta charset="utf-8"><style>
html,body{{margin:0;height:100%;overflow:hidden}}
body{{background:radial-gradient(circle at 80% 0%,#1d2a44 0%,#10131a 58%,#0a0c11 100%);
 color:#eef1f7;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;display:flex;align-items:center;justify-content:center}}
.wrap{{max-width:1140px;padding:0 48px;width:100%}}
h2{{font-size:50px;margin:0 0 10px;letter-spacing:-.5px}}
h2 span{{color:#ffd54a}}
.sub{{color:#9aa4b8;font-size:21px;margin:0 0 34px}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}}
.card{{background:#181d28;border:1px solid #273049;border-radius:20px;padding:24px 22px;min-height:250px}}
h3{{margin:0 0 14px;font-size:24px;color:#ffd54a}}
.file{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:15px;color:#9fd9e3;
 background:#0f131b;border:1px solid #232a38;border-radius:10px;padding:10px 12px;word-break:break-all}}
.card .sub{{font-size:15px;margin:12px 0 12px}}
.cmds code{{display:block;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13.5px;
 background:#0f131b;border:1px solid #232a38;border-radius:8px;padding:8px 10px;margin:6px 0;color:#eef1f7;word-break:break-all}}
.foot{{color:#8a96ad;font-size:18px;margin-top:30px}}
.foot b{{color:#eef1f7}}
</style></head><body><div class="wrap">
<h2>Instalacija: <span>jedan fajl, par klikova</span></h2>
<p class="sub">Izaberi svoj računar — sve ostalo radi čarobnjak u browseru.</p>
<div class="grid">{cards}</div>
<p class="foot">Wizard se otvara na <b>http://127.0.0.1:8770/setup</b> · podaci ostaju na tvom računaru</p>
</div></body></html>"""


def slide_outro_html() -> str:
    return """<!doctype html><html lang="sr"><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;overflow:hidden}
body{background:radial-gradient(circle at 50% 20%,#1d2a44 0%,#10131a 58%,#0a0c11 100%);
 color:#eef1f7;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;display:flex;align-items:center;justify-content:center;text-align:center}
.wrap{padding:0 48px}
.face{font-size:92px;margin-bottom:10px}
h1{font-size:82px;margin:0 0 10px;letter-spacing:-1px}
h1 span{color:#ffd54a}
.tag{font-size:28px;color:#c8d2e6;margin:0 0 28px}
.pills span{display:inline-block;background:#1d2536;border:1px solid #2c3750;color:#9fd9e3;
 border-radius:999px;padding:8px 16px;font-size:18px;margin:0 6px 8px 0}
.links{font-size:22px;color:#eef1f7;margin-top:26px;line-height:1.7}
.links b{color:#ffd54a}
.small{color:#8a96ad;font-size:17px;margin-top:16px}
</style></head><body><div class="wrap">
<div class="face">🙂</div>
<h1>Remi <span>OS</span></h1>
<p class="tag">Local brain for a kids' robot</p>
<div class="pills"><span>Windows</span><span>Linux</span><span>Raspberry Pi</span></div>
<div class="links"><b>Source:</b> github.com/jonkos/remi</div>
<p class="small">Open source · lokalno · privatno</p>
</div></body></html>"""


# --------------------------------------------------------------------------- CDP
class CDP:
    def __init__(self, ws):
        self.ws = ws
        self._next = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._send_lock = asyncio.Lock()
        self.frames: list[tuple[float, bytes]] = []
        self.t0 = time.monotonic()
        self._reader = asyncio.create_task(self._read())

    def reset_clock(self) -> None:
        self.frames.clear()
        self.t0 = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self.t0

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                if "id" in msg:
                    fut = self._pending.pop(msg["id"], None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(RuntimeError(str(msg["error"])))
                        else:
                            fut.set_result(msg.get("result") or {})
                elif msg.get("method") == "Page.screencastFrame":
                    params = msg.get("params") or {}
                    try:
                        data = base64.b64decode(params.get("data", ""))
                    except Exception:  # noqa: BLE001
                        data = b""
                    if data:
                        self.frames.append((self.now(), data))
                    sid = params.get("sessionId")
                    if sid is not None:
                        asyncio.create_task(self._ack(sid))
        except Exception:  # noqa: BLE001
            pass

    async def _ack(self, session_id) -> None:
        try:
            await self.send("Page.screencastFrameAck", {"sessionId": session_id})
        except Exception:  # noqa: BLE001
            pass

    async def send(self, method: str, params: dict | None = None):
        self._next += 1
        mid = self._next
        fut = asyncio.get_running_loop().create_future()
        self._pending[mid] = fut
        async with self._send_lock:
            await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        return await asyncio.wait_for(fut, timeout=180)

    async def ev(self, expr: str, timeout: float = 90.0):
        res = await asyncio.wait_for(
            self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                           "awaitPromise": True}),
            timeout=timeout,
        )
        if res.get("exceptionDetails"):
            raise RuntimeError(res["exceptionDetails"].get("exception", {}).get("description")
                               or str(res["exceptionDetails"]))
        return (res.get("result") or {}).get("value")

    async def wait(self, expr: str, timeout: float = 90.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if await self.ev(expr):
                    return True
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.2)
        info = ""
        try:
            info = await self.ev(
                "JSON.stringify({active: Array.from(document.querySelectorAll('.step-section.active'))"
                ".map(e => e.id), msg: (document.getElementById('msg') || {}).innerText || '',"
                " setupErr: (document.getElementById('setupError') || {}).innerText || '',"
                " title: document.title})"
            )
        except Exception:  # noqa: BLE001
            pass
        raise TimeoutError(f"wait timeout: {expr[:140]} | {info}")

    async def navigate(self, url: str, settle: float = 0.5) -> None:
        await self.send("Page.navigate", {"url": url})
        await asyncio.sleep(settle)

    async def screenshot_jpeg(self, quality: int = 88) -> bytes:
        res = await self.send("Page.captureScreenshot", {"format": "jpeg", "quality": quality})
        return base64.b64decode(res.get("data", ""))


# --------------------------------------------------------------------------- recording
async def record(args) -> None:
    try:
        import websockets  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("Nedostaje 'websockets' (dolazi uz uvicorn[standard]).") from exc

    browser = find_browser(args.browser)
    if not browser:
        raise SystemExit("Ne nalazim Chromium/Chrome/Edge (postavi --browser ili REMI_BROWSER).")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("Nedostaje ffmpeg u PATH-u.")

    tmp = Path(tempfile.mkdtemp(prefix="remi-demo-"))
    home = tmp / "home"
    voice_dir = None if args.no_voice else find_voice_dir(args.voice_dir)
    if not args.no_voice and voice_dir is None:
        print("Napomena: srpski Piper glas nije nadjen — snimam nemi video (bez naracije).")

    # 1) glas/naracija + kopija glasa u demo home (da wizard vidi Piper)
    narr_pcm: list[bytes] | None = None
    if voice_dir is not None:
        from remi_os.config import Config
        from remi_os.paths import AppPaths
        from remi_os.tts import TTS

        paths = AppPaths(home)
        paths.ensure()
        paths.piper_dir.mkdir(parents=True, exist_ok=True)
        for f in voice_dir.glob("sr_RS-serbski_institut-medium.onnx*"):
            shutil.copy2(f, paths.piper_dir / f.name)
        cfg = Config()
        cfg.tts.engine = "piper"
        tts = TTS(cfg, paths)
        if tts.info().get("piper"):
            print("Sinteza naracije (Piper)...")
            narr_pcm = []
            for line in NARRATION:
                pcm = tts.synth(line)
                if not pcm:
                    narr_pcm = None
                    break
                narr_pcm.append(pcm)
        else:
            print("Napomena: Piper glas nije učitan — snimam bez naracije.")
        try:
            tts.shutdown()
        except Exception:  # noqa: BLE001
            pass

    # 2) lažni LLM server
    fake_port = free_port()
    llm = http.server.ThreadingHTTPServer(("127.0.0.1", fake_port), FakeLLM)
    threading.Thread(target=llm.serve_forever, daemon=True).start()

    # 3) Remi OS server (svež setup)
    port = free_port()
    env = os.environ.copy()
    env["REMI_OS_HOME"] = str(home)
    env["REMI_OS_MDNS"] = "0"
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1]) + os.pathsep + env.get("PYTHONPATH", "")
    srv = subprocess.Popen(
        [sys.executable, "-m", "remi_os", "serve", "--no-browser", "--host", "127.0.0.1",
         "--port", str(port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"

    # 4) slajdovi (HTML fajlovi)
    slides = tmp / "slides"
    slides.mkdir()
    (slides / "intro.html").write_text(slide_intro_html(), encoding="utf-8")
    (slides / "install.html").write_text(slide_install_html(), encoding="utf-8")
    (slides / "outro.html").write_text(slide_outro_html(), encoding="utf-8")
    slide_intro = (slides / "intro.html").as_uri()
    slide_install = (slides / "install.html").as_uri()
    slide_outro = (slides / "outro.html").as_uri()

    # 5) browser
    user_dir = tmp / "browser"
    cdp_port = free_port()
    proc = subprocess.Popen(
        [browser, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
         "--autoplay-policy=no-user-gesture-required",
         f"--remote-debugging-port={cdp_port}", f"--user-data-dir={user_dir}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    poster_path = Path(args.poster) if args.poster else None
    scene_bounds: list[tuple[float, float]] = []
    end_time = 0.0
    try:
        # cekaj server i browser
        for _ in range(160):
            try:
                if http_json(base + "/health").get("ok"):
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Remi OS server nije podigao /health na " + base)

        page = None
        for _ in range(160):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=3) as r:
                    targets = json.loads(r.read())
                page = next((t for t in targets if t.get("type") == "page"), None)
                if page:
                    break
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.3)
        if not page:
            raise RuntimeError("Browser CDP target nije dostupan.")

        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
            cdp = CDP(ws)
            await cdp.send("Page.enable")
            await cdp.send("Emulation.setDeviceMetricsOverride",
                           {"width": WIDTH, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False})
            cdp.reset_clock()
            await cdp.send("Page.startScreencast",
                           {"format": "jpeg", "quality": 82, "maxWidth": WIDTH, "maxHeight": HEIGHT,
                            "everyNthFrame": 1})

            async def scene(action, narr_index: int, min_total: float = 3.0) -> None:
                start = cdp.now()
                await action()
                target = min_total
                if narr_pcm is not None and narr_index < len(narr_pcm):
                    narr_dur = len(narr_pcm[narr_index]) / 2 / RATE
                    target = max(target, narr_dur + 1.1)
                elapsed = cdp.now() - start
                if elapsed < target:
                    await asyncio.sleep(target - elapsed)
                end = cdp.now()
                scene_bounds.append((start, end))
                print(f"  scena {len(scene_bounds)}: {start:.1f}s → {end:.1f}s")

            # scena 1: uvodni slajd + poster
            async def s_intro():
                await cdp.navigate(slide_intro, 0.8)
                if poster_path:
                    poster_path.parent.mkdir(parents=True, exist_ok=True)
                    poster_path.write_bytes(await cdp.screenshot_jpeg(90))

            await scene(s_intro, 0, 3.5)

            # scena 2: slajd sa uputstvom za instalaciju
            async def s_install():
                await cdp.navigate(slide_install, 0.8)

            await scene(s_install, 1, 3.5)

            # scena 3: wizard koraci 1-3 (hardver → backend remote → veza radi)
            async def s_wizard1():
                await cdp.navigate(base + "/setup", 0.7)
                await cdp.wait("document.querySelector('#step-1').classList.contains('active') && "
                               "!!document.querySelector('#hwSummary table')", 40)
                await asyncio.sleep(0.9)
                await cdp.ev("document.getElementById('btnNext').click(); true")
                await cdp.wait("document.querySelector('#step-2').classList.contains('active')")
                await cdp.ev(
                    "(() => {"
                    "  document.querySelector('.opt-card[data-backend=\"remote\"] input').click();"
                    f" document.getElementById('remoteBaseUrl').value = 'http://127.0.0.1:{fake_port}/v1';"
                    "  document.getElementById('remoteApiKey').value = 'demo';"
                    "  document.getElementById('remoteModel').value = 'demo-model';"
                    "  return true;"
                    "})()"
                )
                await cdp.wait("document.getElementById('remotePanel').hidden === false")
                await asyncio.sleep(1.2)
                await cdp.ev("document.getElementById('btnNext').click(); true")
                await cdp.wait("document.querySelector('#step-3').classList.contains('active')")
                await asyncio.sleep(0.6)
                await cdp.ev("document.querySelector('#step3Info button').click(); true")
                await cdp.wait(
                    "(document.getElementById('llmStartStatus') || {}).textContent && "
                    "document.getElementById('llmStartStatus').textContent.indexOf('Mozak radi') === 0",
                    60,
                )
                await asyncio.sleep(1.0)
                await cdp.ev("document.getElementById('btnNext').click(); true")
                await cdp.wait("document.querySelector('#step-4').classList.contains('active')")
                await asyncio.sleep(0.5)

            await scene(s_wizard1, 2, 6.0)

            # scena 4: wizard koraci 4-5 (test mozga, saglasnost, profil + simulator link)
            async def s_wizard2():
                await cdp.ev("document.getElementById('btnTestLlm').click(); true")
                await cdp.wait("document.getElementById('testResult').innerText.indexOf('Zdravo! Ja sam Remi') >= 0", 60)
                await asyncio.sleep(1.0)
                await cdp.ev("document.getElementById('consentCheck').click(); true")
                await cdp.wait("document.getElementById('consentCheck').checked === true")
                await asyncio.sleep(0.8)
                await cdp.ev("document.getElementById('btnNext').click(); true")
                await cdp.wait("document.querySelector('#step-5').classList.contains('active')")
                await asyncio.sleep(0.7)
                await cdp.ev(
                    "(() => { const s = document.getElementById('robotProfile');"
                    " s.value = 'pc-audio'; s.dispatchEvent(new Event('change')); return true; })()"
                )
                await cdp.wait("document.getElementById('robotSteps').innerText.indexOf('/sim?token=') >= 0")
                await asyncio.sleep(0.8)
                await cdp.ev("document.getElementById('simCard').scrollIntoView({block:'center'}); true")
                await asyncio.sleep(1.6)
                await cdp.ev("document.getElementById('btnNext').click(); true")
                await cdp.wait("document.body.innerText.indexOf('Remi OS je spreman') >= 0")
                await asyncio.sleep(1.4)

            await scene(s_wizard2, 3, 6.0)

            # scena 5: simulator (/sim) - tekstualni razgovor
            async def s_sim():
                await asyncio.to_thread(http_json, base + "/api/setup/config", {"tts": {"engine": "none"}})
                state = await asyncio.to_thread(http_json, base + "/api/setup/state")
                token = state["pairing"]["token"]
                await cdp.navigate(base + "/sim?token=" + token, 0.8)
                await cdp.wait("document.getElementById('simStatus').textContent.indexOf('Povezan') >= 0", 30)
                await asyncio.sleep(0.8)
                await cdp.ev(
                    "document.getElementById('simText').value = 'Hej Remi, ispričaj mi priču o zmaju!';"
                    " document.getElementById('simSend').click(); true"
                )
                await cdp.wait("document.getElementById('simLog').innerText.indexOf('mali zmaj') >= 0", 45)
                await asyncio.sleep(1.8)

            await scene(s_sim, 4, 6.0)

            # scena 6: companion panel (kao na telefonu)
            async def s_panel():
                state = await asyncio.to_thread(http_json, base + "/api/setup/state")
                token = state["pairing"]["token"]
                await cdp.navigate(base + "/companion?token=" + token, 0.8)
                await cdp.wait("document.getElementById('usedText').textContent !== '—'", 30)
                await asyncio.sleep(1.6)
                await cdp.ev("document.getElementById('recentList').scrollIntoView({block:'center'}); true")
                await asyncio.sleep(1.8)

            await scene(s_panel, 5, 5.0)

            # scena 7: odjavni slajd
            async def s_outro():
                await cdp.navigate(slide_outro, 0.8)

            await scene(s_outro, 6, 4.0)

            end_time = cdp.now()
            await cdp.send("Page.stopScreencast")
            frames = sorted(cdp.frames, key=lambda x: x[0])
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=8)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass
        try:
            srv.terminate()
            srv.wait(timeout=8)
        except Exception:  # noqa: BLE001
            try:
                srv.kill()
            except Exception:  # noqa: BLE001
                pass
        llm.shutdown()
        llm.server_close()

    try:
        if not frames:
            raise RuntimeError("Nije snimljen nijedan frame (screencast nije radio).")
        print(f"Frame-ova: {len(frames)}, trajanje: {end_time:.1f}s")

        # 6) upiši frame-ove + concat list
        frames_dir = tmp / "frames"
        frames_dir.mkdir()
        entries: list[tuple[bytes, float]] = []
        if frames[0][0] > 0.05:
            entries.append((frames[0][1], frames[0][0]))
        for i, (ts, data) in enumerate(frames):
            end = frames[i + 1][0] if i + 1 < len(frames) else end_time
            entries.append((data, max(0.02, end - ts)))
        concat_lines = ["ffconcat version 1.0"]
        last_path = None
        for i, (data, dur) in enumerate(entries):
            p = frames_dir / f"f{i:05d}.jpg"
            p.write_bytes(data)
            last_path = p
            concat_lines.append(f"file '{p.as_posix()}'")
            concat_lines.append(f"duration {dur:.4f}")
        if last_path is not None:
            concat_lines.append(f"file '{last_path.as_posix()}'")
        list_path = tmp / "frames.txt"
        list_path.write_text("\n".join(concat_lines), encoding="utf-8")

        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        video_tmp = tmp / "video_only.mp4"
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", str(list_path), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
             "-preset", "medium", "-crf", "20", "-movflags", "+faststart", "-an", str(video_tmp)],
            check=True,
        )

        # 7) audio track (naracija poravnata po scenama) ili nemi video
        if narr_pcm:
            rate = RATE
            out_pcm = bytearray()
            cursor = 0.0

            def add_silence(sec: float) -> None:
                nonlocal out_pcm
                n = int(round(sec * rate))
                if n > 0:
                    out_pcm.extend(b"\x00\x00" * n)

            for i, (start, end) in enumerate(scene_bounds):
                if start > cursor:
                    add_silence(start - cursor)
                    cursor = start
                pcm = narr_pcm[i] if i < len(narr_pcm) else b""
                if pcm:
                    narr_dur = len(pcm) / 2 / rate
                    want = start + 0.35
                    if want + narr_dur > end:
                        want = max(start, end - narr_dur - 0.1)
                    if want < cursor:
                        want = cursor
                    add_silence(want - cursor)
                    cursor = want
                    out_pcm.extend(pcm)
                    cursor += narr_dur
                if end > cursor:
                    add_silence(end - cursor)
                    cursor = end
            total = max(end_time, cursor)
            if total > cursor:
                add_silence(total - cursor)
            audio_wav = tmp / "narration.wav"
            with wave.open(str(audio_wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(bytes(out_pcm))
            subprocess.run(
                [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_tmp),
                 "-i", str(audio_wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                 "-shortest", "-movflags", "+faststart", str(out)],
                check=True,
            )
        else:
            shutil.copyfile(video_tmp, out)
        print(f"Video: {out} ({out.stat().st_size / 1048576:.1f} MB)")
        if args.poster and Path(args.poster).is_file():
            print(f"Poster: {args.poster}")
    finally:
        if not args.keep_temp:
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print(f"Temp sačuvan: {tmp}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Snimi demo video Remi OS-a (screen recording + naracija)")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="izlazni MP4")
    ap.add_argument("--poster", default=str(DEFAULT_POSTER), help="poster JPG (prvi kadar)")
    ap.add_argument("--browser", default="", help="putanja do Chrome/Chromium/Edge")
    ap.add_argument("--voice-dir", default="", help="direktorijum sa srpskim Piper glasom")
    ap.add_argument("--no-voice", action="store_true", help="bez naracije (nemi video)")
    ap.add_argument("--keep-temp", action="store_true", help="ne briši temp direktorijum")
    args = ap.parse_args(argv)
    asyncio.run(record(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
