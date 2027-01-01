#!/usr/bin/env python3
"""Headless browser E2E smoke test za Remi OS setup wizard i companion panel.

Pokretanje:
    python scripts/browser_smoke.py --base-url http://127.0.0.1:8796
    python scripts/browser_smoke.py --base-url http://127.0.0.1:8796 --browser /putanja/do/chrome

Zahteva:
- svež Remi OS server (setup_complete=False) na --base-url (npr. REMI_OS_HOME=$(mktemp -d)),
- Chromium/Chrome/Edge (auto-detekcija; ili REMI_BROWSER / --browser),
- Python paket `websockets` (dolazi uz `uvicorn[standard]`).

Skript sam podiže lažni OpenAI-kompatibilni server (remote backend), prolazi kroz wizard
(izbor remote backenda, test mozga, saglasnost, profil robota, companion QR, završetak) i
proverava /companion?token=... stranicu (token u localStorage, čist URL). Exit 0 = OK.
"""

from __future__ import annotations

import argparse
import asyncio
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

try:
    import websockets
except ImportError:  # pragma: no cover
    print("Nedostaje 'websockets' (dolazi uz uvicorn[standard]).", file=sys.stderr)
    raise SystemExit(2)


class FakeLLM(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D401
        pass

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            body = json.dumps({"object": "list", "data": [{"id": "test-model"}]}).encode()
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
            payload = json.loads(raw or b"{}")
        except Exception:  # noqa: BLE001
            payload = {}
        if self.path.startswith("/v1/chat/completions"):
            if isinstance(payload, dict) and payload.get("stream"):
                chunks = [
                    {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": 0,
                     "model": "test-model",
                     "choices": [{"index": 0, "delta": {"role": "assistant", "content": "Zdravo iz "},
                                  "finish_reason": None}]},
                    {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": 0,
                     "model": "test-model",
                     "choices": [{"index": 0, "delta": {"content": "browser testa!"},
                                  "finish_reason": None}]},
                    {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": 0,
                     "model": "test-model",
                     "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
                ]
                sse = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
                body = sse.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            body = json.dumps({
                "choices": [{"message": {"role": "assistant", "content": "Zdravo iz browser testa!"}}]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def find_browser() -> str | None:
    env = os.environ.get("REMI_BROWSER", "").strip()
    if env and os.path.isfile(env):
        return env
    if sys.platform != "win32":
        for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                     "microsoft-edge", "msedge"):
            p = shutil.which(name)
            if p:
                return p
    split = 2 if sys.platform == "win32" else 0
    candidates: list[str] = []
    if sys.platform == "win32":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(pf86, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf, r"Microsoft\Edge\Application\msedge.exe"),
            os.path.join(pf, r"Google\Chrome\Application\chrome.exe"),
            os.path.join(pf86, r"Google\Chrome\Application\chrome.exe"),
            os.path.join(local, r"Google\Chrome\Application\chrome.exe"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read() or b"{}")


async def run(base_url: str, browser_path: str, fake_port: int) -> None:
    user_dir = tempfile.mkdtemp(prefix="remi-browser-")
    cdp_port = free_port()
    proc = subprocess.Popen(
        [browser_path, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
         f"--remote-debugging-port={cdp_port}", f"--user-data-dir={user_dir}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        page = None
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            try:
                targets = get_json(f"http://127.0.0.1:{cdp_port}/json")
                page = next((t for t in targets if t.get("type") == "page"), None)
                if page:
                    break
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(0.35)
        if page is None:
            raise RuntimeError("Browser CDP target nije dostupan (headless browser nije startovao).")

        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=32 * 1024 * 1024) as ws:
            counter = {"id": 0}

            async def ev(expr: str, timeout: float = 60.0):
                counter["id"] += 1
                mid = counter["id"]
                await ws.send(json.dumps({
                    "id": mid, "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True, "awaitPromise": True},
                }))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
                    if msg.get("id") == mid:
                        if "error" in msg:
                            raise RuntimeError(msg["error"])
                        res = msg["result"]
                        if res.get("exceptionDetails"):
                            raise RuntimeError(
                                res["exceptionDetails"].get("exception", {}).get("description")
                                or str(res["exceptionDetails"]))
                        return res.get("result", {}).get("value")

            async def wait(expr: str, timeout: float = 60.0) -> bool:
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    try:
                        if await ev(expr):
                            return True
                    except Exception:  # noqa: BLE001
                        pass
                    await asyncio.sleep(0.25)
                raise TimeoutError(f"wait_js timeout: {expr[:140]}")

            async def nav(url: str) -> None:
                counter["id"] += 1
                await ws.send(json.dumps({
                    "id": counter["id"], "method": "Page.navigate", "params": {"url": url},
                }))
                await asyncio.sleep(0.6)

            await ws.send(json.dumps({"id": 900000, "method": "Page.enable"}))

            # 1) Wizard: dobrodošli -> izbor backenda (remote)
            await nav(base_url + "/setup")
            await wait("document.querySelector('#step-1').classList.contains('active') && !!document.querySelector('#hwSummary table')")
            await ev("document.getElementById('btnNext').click()")
            await wait("document.querySelector('#step-2').classList.contains('active')")
            await ev(
                "(() => {"
                "  document.querySelector('.opt-card[data-backend=\"remote\"] input').click();"
                f" document.getElementById('remoteBaseUrl').value = 'http://127.0.0.1:{fake_port}/v1';"
                "  document.getElementById('remoteApiKey').value = 'test';"
                "  document.getElementById('remoteModel').value = 'test-model';"
                "  return true;"
                "})()"
            )
            await wait("document.getElementById('remotePanel').hidden === false")
            await ev("document.getElementById('btnNext').click()")

            # 2) Provera veze (start-llm) -> korak 4
            await wait("document.querySelector('#step-3').classList.contains('active')")
            await ev("document.querySelector('#step3Info button').click()")
            await wait(
                "(document.getElementById('llmStartStatus') || {}).textContent && "
                "document.getElementById('llmStartStatus').textContent.indexOf('Brain running') === 0", 90)
            await ev("document.getElementById('btnNext').click()")
            await wait("document.querySelector('#step-4').classList.contains('active')")

            # 3) Test mozga
            await ev("document.getElementById('btnTestLlm').click()")
            await wait("document.getElementById('testResult').innerText.indexOf('Zdravo iz browser testa') >= 0", 90)

            # 4) Saglasnost -> korak 5
            await ev("document.getElementById('consentCheck').click()")
            await wait("document.getElementById('consentCheck').checked === true")
            await asyncio.sleep(0.4)
            await ev("document.getElementById('btnNext').click()")
            await wait("document.querySelector('#step-5').classList.contains('active')")

            # 5) Profil robota + companion QR
            await wait("document.getElementById('robotProfile').options.length >= 3")
            await ev(
                "(() => { const s = document.getElementById('robotProfile');"
                " s.value = 'openai-compatible'; s.dispatchEvent(new Event('change')); return true; })()"
            )
            await wait("document.getElementById('robotSteps').innerText.indexOf('http://') >= 0")
            await wait(
                "document.getElementById('companionQr') && document.getElementById('companionQr').getAttribute('src')"
                " && document.getElementById('companionQr').getAttribute('src').indexOf('qr.svg') >= 0")
            await ev("document.getElementById('btnNext').click()")
            await wait("document.body.innerText.indexOf('Remi OS is ready') >= 0")

            # 6) Companion panel sa tokenom (kao na telefonu)
            state = get_json(base_url + "/api/setup/state")
            token = state["pairing"]["token"]
            await nav(base_url + "/companion?token=" + token)
            await wait("document.getElementById('usedText').textContent !== '—'", 60)
            if await ev("location.search.indexOf('token') >= 0"):
                raise RuntimeError("Token je ostao u URL-u companion stranice.")
            if not await ev("localStorage.getItem('remi_token') === " + json.dumps(token)):
                raise RuntimeError("Token nije sačuvan u localStorage.")

            # 7) Simulator (/sim): WS + tekstualni unos (racunar/telefon kao robot)
            try:
                req = urllib.request.Request(
                    base_url + "/api/setup/config",
                    data=json.dumps({"tts": {"engine": "none"}}).encode(),
                    headers={"Content-Type": "application/json"}, method="POST",
                )
                urllib.request.urlopen(req, timeout=10).read()
            except Exception:  # noqa: BLE001
                pass
            await nav(base_url + "/sim?token=" + token)
            await wait("document.getElementById('simStatus').textContent.indexOf('Connected') >= 0", 30)
            if await ev("location.search.indexOf('token') >= 0"):
                raise RuntimeError("Token je ostao u URL-u /sim stranice.")
            await ev("document.getElementById('simText').value = 'Zdravo'; "
                     "document.getElementById('simSend').click(); true")
            await wait("document.getElementById('simLog').innerText.indexOf('Zdravo iz browser testa') >= 0", 60)
            print("browser smoke: wizard + companion + simulator OK")
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=8)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass
        shutil.rmtree(user_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Headless browser smoke test za Remi OS")
    ap.add_argument("--base-url", default="http://127.0.0.1:8796")
    ap.add_argument("--browser", default="", help="putanja do Chrome/Chromium/Edge (default: auto)")
    args = ap.parse_args(argv)
    base_url = args.base_url.rstrip("/")
    browser = args.browser or find_browser()
    if not browser or not os.path.isfile(browser):
        print("Ne nalazim Chromium/Chrome/Edge (postavi REMI_BROWSER ili --browser).", file=sys.stderr)
        return 2
    # Iskljuci podrazumevano tiho vreme (21:00-07:00): test se izvrsava u bilo koje doba dana.
    try:
        req = urllib.request.Request(
            base_url + "/api/setup/config",
            data=json.dumps({"parental": {"daily_limit_min": 0, "bedtime_start": "", "bedtime_end": ""}}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:  # noqa: BLE001
        pass
    fake_port = free_port()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", fake_port), FakeLLM)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for _ in range(160):
            try:
                h = get_json(base_url + "/health")
                if h.get("ok"):
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("Remi OS server nije dostupan na " + base_url)
        asyncio.run(run(base_url, browser, fake_port))
    finally:
        srv.shutdown()
        srv.server_close()
    print("BROWSER SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
