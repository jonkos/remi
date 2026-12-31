"""
Remi server - most izmedju ESP32 robota (1.85C-BOX) i Qwen4 mozga (Windows/llama-server).

Sta radi:
  - Wake word "Hej Remi" (server-side): ESP32 salje VAD segmente, server proverava frazu
  - STT (faster-whisper) -> Qwen4 (OpenAI API, streaming) -> TTS (edge-tts / Piper / espeak)
  - Streaming TTS po recenici + kratak "Hmm" ack -> brzi prvi zvuk
  - Kratki odgovori (persona) + emocije (<emote:...>) + pokreti (<move:...>)
  - Lokalna memorija o detetu (data/memory.json) - bez oblaka
  - Roditeljski rezim: dnevni limit, vreme za spavanje, /stats, remi_report.py
  - Izolacija: cita SAMO svoj workspace (~/remi-workspace)

Pokretanje: python remi_server.py
"""

import asyncio
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from openai import OpenAI, AsyncOpenAI

# ------------------------------------------------------------------ putanje
WORKSPACE = Path(os.getenv("REMI_WORKSPACE", str(Path.home() / "remi-workspace")))
load_dotenv(WORKSPACE / "config/.env")

PERSONA_FILE = WORKSPACE / "persona/remi.md"
LOG_FILE = WORKSPACE / "logs/conversations.jsonl"
MEMORY_FILE = WORKSPACE / "data/memory.json"
PARENTAL_FILE = WORKSPACE / "data/parental.json"
USAGE_FILE = WORKSPACE / "data/usage.json"
PIPER_DIR = WORKSPACE / "piper"
PIPER_MODEL = Path(os.getenv("REMI_PIPER_MODEL", str(PIPER_DIR / "sr_RS-serbski_institut-medium.onnx")))
STYLETTS_DIR = WORKSPACE / "styletts-sr"
STYLETTS_PY = Path(os.getenv("REMI_STYLETTS_PYTHON", str(WORKSPACE / "venv-styletts/bin/python")))
STYLETTS_WORKER = STYLETTS_DIR / "remi_styletts_worker.py"
STYLETTS_VOICE = os.getenv("REMI_STYLETTS_VOICE", "dragana")

# ------------------------------------------------------------------ podesavanja
LLM_BASE = os.getenv("REMI_LLM_BASE_URL", "")
LLM_KEY = os.getenv("REMI_LLM_API_KEY", "")
LLM_MODEL = os.getenv("REMI_LLM_MODEL", "")
LLM_EFFORT = os.getenv("REMI_LLM_REASONING_EFFORT", "none")
LLM_TEMP = float(os.getenv("REMI_LLM_TEMPERATURE", "0.6"))
LLM_MAX_TOKENS = int(os.getenv("REMI_LLM_MAX_TOKENS", "220"))
WS_TOKEN = os.getenv("REMI_WS_TOKEN", "")
WHISPER_MODEL = os.getenv("REMI_WHISPER_MODEL", "small")

# TTS: "edge" (online, najbolji glas), "piper" (offline, ~0.2s), "auto" (edge pa piper)
TTS_ENGINE = os.getenv("REMI_TTS_ENGINE", "edge").strip().lower()
TTS_ENABLED = os.getenv("REMI_TTS", "edge").strip().lower() != "none"
TTS_VOICE = os.getenv("REMI_TTS_VOICE", "sr-RS-SophieNeural")
TTS_RATE = os.getenv("REMI_TTS_RATE", "+0%")
TTS_SAMPLE_RATE = 16000
TTS_AUDIO_CHUNK = 1024               # 32 ms @16k mono s16le
TTS_LEAD_AHEAD_S = 0.7               # koliko audio-a sme da ide ispred reprodukcije
ACK_ENABLED = os.getenv("REMI_ACK", "1") != "0"
ACK_TEXTS = ["Hmm\u2026", "Aha, da vidimo\u2026", "Hmm, razmi\u0161ljam\u2026"]

# Roditeljski rezim (podesava se u data/parental.json ili .env)
PARENTAL = {
    "daily_limit_min": int(os.getenv("REMI_DAILY_LIMIT_MIN", "30") or "0"),
    "bedtime_start": os.getenv("REMI_BEDTIME_START", "21:00"),
    "bedtime_end": os.getenv("REMI_BEDTIME_END", "07:00"),
}
if PARENTAL_FILE.exists():
    try:
        PARENTAL.update(json.loads(PARENTAL_FILE.read_text()))
    except Exception:
        pass

# Wake word: Whisper ume da napise "Remi" kao "Rimi"/"Remy" - zato varijante.
WAKE_RE = re.compile(r"(?i)\b(remi|rimi|remy|reni|remmi)\b")
WAKE_GREETING_TEXTS = {"hej", "ej", "e", "hej hej", "ej ej"}
MOVE_RE = re.compile(r"<move:(\w+):(\d+)>")
EMOTE_RE = re.compile(r"<emote:(\w+)>")
EMOTES = {"neutral", "happy", "sad", "surprised", "thinking", "sleepy", "curious", "love"}

BLOCK_TEXTS = {
    "limit": "Uf, dosta za danas! Remi je umoran i ide da spava. Vidimo se sutra!",
    "bedtime": "Kasno je! Remi ide da spava. Laku noc!",
}

llm = OpenAI(base_url=LLM_BASE, api_key=LLM_KEY, timeout=120)
llm_async = AsyncOpenAI(base_url=LLM_BASE, api_key=LLM_KEY, timeout=120)
_whisper = None
_TTS_CACHE: dict[str, bytes] = {}
_ACK_PCM: list[bytes] = []


# ------------------------------------------------------------------ STT
def get_whisper():
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(WHISPER_MODEL, device="auto", compute_type="int8")
    return _whisper


def transcribe(pcm_bytes: bytes) -> str:
    """16kHz int16 mono -> tekst."""
    audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    segments, _ = get_whisper().transcribe(audio, language="sr", beam_size=5)
    return " ".join(s.text for s in segments).strip()


# ------------------------------------------------------------------ TTS
def _ffmpeg_to_pcm16k(data: bytes, in_fmt: str, in_rate: int, in_ch: int = 1) -> bytes:
    if in_fmt == "wav":
        src = ["-i", "pipe:0"]
    else:
        src = ["-f", in_fmt, "-ar", str(in_rate), "-ac", str(in_ch), "-i", "pipe:0"]
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", *src,
         "-f", "s16le", "-ac", "1", "-ar", str(TTS_SAMPLE_RATE), "pipe:1"],
        input=data, capture_output=True, timeout=60,
    )
    if proc.returncode != 0:
        print("[tts] ffmpeg greska:", proc.stderr.decode(errors="ignore")[:200])
        return b""
    return proc.stdout


def synth_edge_pcm(text: str) -> bytes:
    import edge_tts

    async def _gen() -> bytes:
        comm = edge_tts.Communicate(text, TTS_VOICE, rate=TTS_RATE)
        out = bytearray()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                out.extend(chunk["data"])
        return bytes(out)

    mp3 = asyncio.run(_gen())
    if not mp3:
        return b""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-f", "s16le", "-ac", "1", "-ar", str(TTS_SAMPLE_RATE), "pipe:1"],
        input=mp3, capture_output=True, timeout=60,
    )
    if proc.returncode != 0:
        print("[tts] ffmpeg greska:", proc.stderr.decode(errors="ignore")[:200])
        return b""
    return proc.stdout


_piper_voice = None


def synth_piper_pcm(text: str) -> bytes:
    """Offline srpski Piper glas (sr_RS-serbski_institut-medium) ~0.2 s."""
    global _piper_voice
    if not PIPER_MODEL.exists():
        return b""
    from piper import PiperVoice
    if _piper_voice is None:
        _piper_voice = PiperVoice.load(str(PIPER_MODEL))
    sr = int(_piper_voice.config.sample_rate)
    raw = b"".join(c.audio_int16_bytes for c in _piper_voice.synthesize(text))
    if not raw:
        return b""
    return _ffmpeg_to_pcm16k(raw, "s16le", sr, 1)


_styletts_proc = None


def _styletts_worker():
    global _styletts_proc
    import atexit
    if _styletts_proc is None or _styletts_proc.poll() is not None:
        if not (STYLETTS_PY.exists() and STYLETTS_WORKER.exists()):
            return None
        _styletts_proc = subprocess.Popen(
            [str(STYLETTS_PY), str(STYLETTS_WORKER)], cwd=str(STYLETTS_DIR),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        line = _styletts_proc.stdout.readline()
        if not line:
            return None
        atexit.register(lambda: _styletts_proc and _styletts_proc.terminate())
    return _styletts_proc


def synth_styletts_pcm(text: str) -> bytes:
    """Offline srpski StyleTTS2 (adlinga/styletts2-76m-serbian, Apache 2.0) ~1-2 s/recenica."""
    import base64
    p = _styletts_worker()
    if p is None:
        return b""
    p.stdin.write(json.dumps({"text": text, "voice": STYLETTS_VOICE}) + "\n")
    p.stdin.flush()
    line = p.stdout.readline()
    if not line:
        return b""
    r = json.loads(line)
    if not r.get("ok"):
        print("[tts] styletts greska:", r.get("error"))
        return b""
    return base64.b64decode(r["pcm_b64"])

def synth_espeak_pcm(text: str) -> bytes:
    """Krajnji offline fallback: espeak-ng srpski."""
    try:
        proc = subprocess.run(
            ["espeak-ng", "-v", "sr", "-s", "150", "--stdout", text],
            capture_output=True, timeout=30,
        )
        if proc.returncode != 0 or not proc.stdout:
            return b""
        return _ffmpeg_to_pcm16k(proc.stdout, "wav", 22050, 1)
    except Exception as e:
        print("[tts] espeak greska:", e)
        return b""


def _ffmpeg_decode_any(data: bytes) -> bytes:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-f", "s16le", "-ac", "1", "-ar", str(TTS_SAMPLE_RATE), "pipe:1"],
        input=data, capture_output=True, timeout=60,
    )
    if proc.returncode != 0:
        print("[tts] ffmpeg greska:", proc.stderr.decode(errors="ignore")[:200])
        return b""
    return proc.stdout


def synth_gtts_pcm(text: str) -> bytes:
    """Google Translate TTS (gTTS) srpski - besplatno, online."""
    import io
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang="sr").write_to_fp(buf)
    return _ffmpeg_decode_any(buf.getvalue())


def synth_tts_pcm(text: str) -> bytes:
    """TTS lanac po REMI_TTS_ENGINE: gtts | edge | piper | espeak | auto; uvek fallback piper -> espeak."""
    if not TTS_ENABLED or not text.strip():
        return b""
    order = {
        "edge": ["edge"],
        "gtts": ["gtts"],
        "piper": ["piper"],
        "espeak": ["espeak"],
        "styletts": ["styletts"],
        "auto": ["gtts", "edge", "piper"],
    }.get(TTS_ENGINE, [TTS_ENGINE])
    chain = order + ["piper", "espeak"]
    seen = set()
    for eng in chain:
        if eng in seen:
            continue
        seen.add(eng)
        pcm = b""
        try:
            if eng == "edge":
                pcm = synth_edge_pcm(text)
            elif eng == "gtts":
                pcm = synth_gtts_pcm(text)
            elif eng == "styletts":
                pcm = synth_styletts_pcm(text)
            elif eng == "piper":
                pcm = synth_piper_pcm(text)
            elif eng == "espeak":
                pcm = synth_espeak_pcm(text)
        except Exception as e:
            print(f"[tts] {eng} greska:", repr(e)[:160])
        if pcm:
            return pcm
        if eng != "piper":
            print(f"[tts] {eng} nije uspeo -> sledeci u lancu")
    return b""


def tts_cached(text: str, key: str = None) -> bytes:
    """TTS sa kesom za ceste kratke fraze."""
    k = key or text
    if k not in _TTS_CACHE:
        _TTS_CACHE[k] = synth_tts_pcm(text)
    return _TTS_CACHE[k]


def warm_tts_cache():
    """Pozadinsko grejanje kesa (ack, pozdrav, poruke za spavanje)."""
    global _ACK_PCM
    try:
        for i, t in enumerate(ACK_TEXTS):
            tts_cached(t, f"ack{i}")
        tts_cached("Hej! Tu sam!", "wake_greeting")
        for k, t in BLOCK_TEXTS.items():
            tts_cached(t, f"block_{k}")
        _ACK_PCM = [_TTS_CACHE.get(f"ack{i}", b"") for i in range(len(ACK_TEXTS))]
    except Exception as e:
        print("[tts] warm greska:", repr(e)[:160])


# ------------------------------------------------------------------ tekst/tagovi
def extract_moves(answer: str):
    """Izdvoji <move:dir:ms> i <emote:ime> tagove; vrati cist tekst."""
    moves = [(m.group(1), int(m.group(2))) for m in MOVE_RE.finditer(answer)]
    emote = None
    for m in EMOTE_RE.finditer(answer):
        if m.group(1).lower() in EMOTES:
            emote = m.group(1).lower()
            break
    clean = EMOTE_RE.sub("", MOVE_RE.sub("", answer)).strip()
    return moves, emote, clean


def parse_emote(text: str):
    for m in EMOTE_RE.finditer(text or ""):
        e = m.group(1).lower()
        if e in EMOTES:
            return e
    return None


def strip_tags(text: str) -> str:
    return MOVE_RE.sub("", EMOTE_RE.sub("", text or "")).strip()


_TTS_CHARS = re.compile(r"[^\w\s.,!?;:()\-\u2013\u2014\u2026\u201e\u201c\u201d\u2018\u2019\u00e1\u00e9\u00ed\u00f3\u00fa\u00fd\u010d\u0107\u0161\u017e\u0111\u00f0]", re.UNICODE)


def clean_for_tts(text: str) -> str:
    """Ukloni emodzije i cudne znake pre TTS-a (edge-tts ume da padne na njima)."""
    t = _TTS_CHARS.sub(" ", text or "")
    t = re.sub(r"\s+", " ", t).strip(" ,;:")
    # ako nema ni jednog slova - preskoci (npr. zvezdice, strelice)
    if not re.search(r"[^\W\d_]", t):
        return ""
    return t


def strip_wake(text: str):
    """'hej remi/rimi/remy' -> ostatak pitanja ('' = samo poziv); None = nema wake."""
    m = WAKE_RE.search(text or "")
    if not m:
        return None
    rest = (text[:m.start()] + " " + text[m.end():]).strip(" ,.!?;:-\n\t")
    rest = re.sub(r"\s+", " ", rest).strip()
    rest = re.sub(r"(?i)^(hej|ej|e|alo|halo)\b[\s,.:;!?-]*", "", rest).strip(" ,.!?;:-")
    if rest.lower() in WAKE_GREETING_TEXTS:
        rest = ""
    return rest


# ------------------------------------------------------------------ memorija
def load_memory() -> dict:
    try:
        return json.loads(MEMORY_FILE.read_text())
    except Exception:
        return {}


def save_memory(mem: dict):
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.write_text(json.dumps(mem, ensure_ascii=False, indent=2))


def system_prompt() -> str:
    base = PERSONA_FILE.read_text().strip()
    mem = load_memory()
    extra = []
    if mem.get("child_name"):
        extra.append(f"Detetovo ime je {mem['child_name']}.")
    if mem.get("age"):
        extra.append(f"Detetov uzrast: {mem['age']}.")
    if mem.get("interests"):
        extra.append("Dete voli: " + ", ".join(mem["interests"][:12]) + ".")
    if mem.get("facts"):
        extra.append("Zapamceno (koristi prirodno, ne nabrajaj): " + "; ".join(mem["facts"][-12:]) + ".")
    if mem.get("last_story"):
        extra.append("Poslednja prica (za 'nastavi pricu'): " + str(mem["last_story"])[:500] + ".")
    if extra:
        base += "\n\nLokalna memorija o detetu (samo za tebe; nemoj je nabrajati naglas):\n" + "\n".join(extra)
    return base


MEM_EXTRACT_PROMPT = """Ti si pomoćnik koji beleži činjenice o detetu iz razgovora sa robotom Remijem.
Pročitaj pitanje deteta i odgovor robota i vrati SAMO JSON (bez teksta okolo):
{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}
Pravila:
- child_name i age samo ako ih je dete jasno reklo.
- interests = šta dete voli (dinosaurs, fudbal, likovi iz crtanih...).
- facts = trajne činjenice o detetu (brat/sestra, kućni ljubimac, škola, omiljeni crtani...).
- last_story = kratak opis priče ako je robot ispričao priču (za kasnije "nastavi priču").
- Izostavi NEIZVESNA ili prazna polja. Ne nagađaj."""


def memory_update(q: str, a: str):
    """Poziva se u pozadini posle odgovora: izdvoji cinjenice i sacuvaj."""
    try:
        resp = llm.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "system", "content": MEM_EXTRACT_PROMPT},
                      {"role": "user", "content": f"Dete: {q}\nRobot: {a}"}],
            temperature=0.2, max_tokens=200,
            **({"reasoning_effort": "none"} if LLM_EFFORT else {}),
        )
        raw = (resp.choices[0].message.content or "").strip()
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return
        data = json.loads(m.group(0))
        mem = load_memory()
        changed = False
        for k in ("child_name", "age"):
            v = data.get(k)
            if isinstance(v, str) and v.strip() and len(v) <= 60:
                mem[k] = v.strip(); changed = True
        for k, limit in (("interests", 20), ("facts", 30)):
            v = data.get(k)
            if isinstance(v, list):
                cur = mem.get(k, [])
                for item in v:
                    if isinstance(item, str) and item.strip() and item.strip() not in cur:
                        cur.append(item.strip()[:160])
                mem[k] = cur[-limit:]; changed = True
        st = data.get("last_story")
        if isinstance(st, str) and st.strip():
            mem["last_story"] = st.strip()[:500]; changed = True
        if changed:
            save_memory(mem)
            print("[mem] azurirano:", json.dumps(mem, ensure_ascii=False)[:200])
    except Exception as e:
        print("[mem] greska:", repr(e)[:160])


# ------------------------------------------------------------------ roditeljski rezim / upotreba
def _load_usage() -> dict:
    try:
        return json.loads(USAGE_FILE.read_text())
    except Exception:
        return {}


def _save_usage(u: dict):
    USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
    USAGE_FILE.write_text(json.dumps(u, ensure_ascii=False, indent=2))


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def usage_today() -> dict:
    u = _load_usage().get(_today(), {})
    return {
        "seconds": float(u.get("seconds", 0.0)),
        "turns": int(u.get("turns", 0)),
        "wakes": int(u.get("wakes", 0)),
    }


def add_usage(seconds: float = 0.0, turns: int = 0, wakes: int = 0):
    allu = _load_usage()
    d = allu.get(_today()) or {}
    d["seconds"] = round(float(d.get("seconds", 0.0)) + seconds, 1)
    d["turns"] = int(d.get("turns", 0)) + turns
    d["wakes"] = int(d.get("wakes", 0)) + wakes
    allu[_today()] = d
    _save_usage(allu)


def parental_cfg() -> dict:
    cfg = dict(PARENTAL)
    if PARENTAL_FILE.exists():
        try:
            cfg.update(json.loads(PARENTAL_FILE.read_text()))
        except Exception:
            pass
    return cfg


def _hhmm(s: str):
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(s or ""))
    return (int(m.group(1)) * 60 + int(m.group(2))) if m else None


def check_blocked():
    cfg = parental_cfg()
    bs, be = _hhmm(cfg.get("bedtime_start", "")), _hhmm(cfg.get("bedtime_end", ""))
    if bs is not None and be is not None:
        now = datetime.now()
        cur = now.hour * 60 + now.minute
        in_window = (bs <= cur < be) if bs <= be else (cur >= bs or cur < be)
        if in_window:
            return "bedtime"
    lim = int(cfg.get("daily_limit_min", 0) or 0)
    if lim > 0 and usage_today()["seconds"] >= lim * 60:
        return "limit"
    return None


def recent_questions(n: int = 10):
    out = []
    try:
        lines = LOG_FILE.read_text().splitlines()[-300:]
    except Exception:
        return out
    today = datetime.now().astimezone().date()
    for ln in lines:
        try:
            rec = json.loads(ln)
            ts = datetime.fromisoformat(rec["ts"]).astimezone().date()
            if ts == today:
                out.append({"ts": rec["ts"], "user": rec.get("user", ""), "assistant": rec.get("assistant", "")})
        except Exception:
            continue
    return out[-n:]


# ------------------------------------------------------------------ log
def log_turn(user_text: str, answer: str):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "user": user_text, "assistant": answer}
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    try:
        os.chmod(LOG_FILE, 0o600)
    except OSError:
        pass


# ------------------------------------------------------------------ audio streaming
async def stream_pcm(ws, pcm: bytes, t0: float, sent_ms: float, lead_s: float = TTS_LEAD_AHEAD_S) -> float:
    """Salje PCM chunkove, drzeci se ~realnog vremena (ne pretici reprodukciju)."""
    for i in range(0, len(pcm), TTS_AUDIO_CHUNK):
        piece = pcm[i:i + TTS_AUDIO_CHUNK]
        await ws.send_bytes(piece)
        sent_ms += len(piece) / (TTS_SAMPLE_RATE * 2.0) * 1000.0
        ahead = sent_ms - (time.monotonic() - t0) * 1000.0
        if ahead > lead_s * 1000.0:
            await asyncio.sleep((ahead - lead_s * 1000.0) / 1000.0)
    return sent_ms


async def send_ack(ws):
    """Kratak 'Hmm...' dok se LLM jos misli (subjektivno smanjuje cekanje)."""
    if not ACK_ENABLED or not _ACK_PCM:
        return
    cands = [p for p in _ACK_PCM if p]
    if not cands:
        return
    pcm = cands[int(time.time()) % len(cands)]
    await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE, "channels": 1, "bytes": len(pcm)})
    t0 = time.monotonic()
    await stream_pcm(ws, pcm, t0, 0.0)
    await ws.send_json({"cmd": "audio_end"})


async def send_say(ws, spoken: str, emote: str, pcm_tts: bytes):
    """Posalji say + (ako ima) audio stream + state idle. Vraca trajanje u ms."""
    if pcm_tts:
        speaking_ms = int(len(pcm_tts) * 1000.0 / (TTS_SAMPLE_RATE * 2))
    else:
        speaking_ms = max(1600, min(12000, len(spoken) * 55))
    await ws.send_json({"cmd": "say", "text": spoken, "emote": emote, "speaking_ms": speaking_ms})
    if pcm_tts:
        await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE,
                            "channels": 1, "bytes": len(pcm_tts)})
        t0 = time.monotonic()
        sent = await stream_pcm(ws, pcm_tts, t0, 0.0)
        await ws.send_json({"cmd": "audio_end"})
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        backlog_s = max(0.0, (sent - elapsed_ms) / 1000.0)
        await asyncio.sleep(backlog_s + 0.35)
        await ws.send_json({"cmd": "state", "state": "idle"})
    return speaking_ms


# ------------------------------------------------------------------ odgovor (streaming po recenici)
_SENTENCE_RE = re.compile(r"[.!?\u2026]+(?=\s|$)")


async def run_streaming_answer(ws, text: str, history: list):
    """LLM stream -> TTS po recenici -> audio chunkovi. Vraca (spoken, broj_pokreta, emote)."""
    msgs = [{"role": "system", "content": system_prompt()}] + history[-20:] + [{"role": "user", "content": text}]
    history.append({"role": "user", "content": text})

    kwargs = dict(model=LLM_MODEL, messages=msgs, temperature=LLM_TEMP, max_tokens=LLM_MAX_TOKENS, stream=True)
    if LLM_EFFORT:
        kwargs["reasoning_effort"] = LLM_EFFORT
    stream = await llm_async.chat.completions.create(**kwargs)

    q: asyncio.Queue = asyncio.Queue()
    full = {"text": ""}

    async def producer():
        buf = ""
        try:
            async for chunk in stream:
                try:
                    delta = chunk.choices[0].delta.content or ""
                except Exception:
                    delta = ""
                if not delta:
                    continue
                full["text"] += delta
                buf += delta
                while True:
                    m = _SENTENCE_RE.search(buf)
                    if not m:
                        break
                    sent = buf[:m.end()]
                    buf = buf[m.end():]
                    clean = strip_tags(sent)
                    if clean:
                        await q.put(clean)
            if buf.strip():
                clean = strip_tags(buf)
                if clean:
                    await q.put(clean)
        except Exception as e:
            print("[llm] stream greska:", repr(e)[:200])
        finally:
            await q.put(None)

    async def consumer():
        first = True
        t0 = None
        sent_ms = 0.0
        while True:
            sent = await q.get()
            if sent is None:
                break
            sent_tts = clean_for_tts(sent)
            if not sent_tts:
                continue
            pcm = await asyncio.to_thread(synth_tts_pcm, sent_tts)
            if not pcm:
                continue
            if first:
                first = False
                emote_now = parse_emote(full["text"]) or "neutral"
                await ws.send_json({"cmd": "say", "text": "", "emote": emote_now, "speaking_ms": 60000})
                await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE,
                                    "channels": 1, "bytes": 0})
                t0 = time.monotonic()
            sent_ms = await stream_pcm(ws, pcm, t0, sent_ms)

        moves, emote, spoken = extract_moves(full["text"])
        if not first:
            if emote:
                await ws.send_json({"cmd": "emote", "emote": emote})
            await ws.send_json({"cmd": "audio_end"})
            if t0 is not None:
                elapsed_ms = (time.monotonic() - t0) * 1000.0
                ahead = sent_ms - elapsed_ms
                if ahead > 0:
                    await asyncio.sleep(ahead / 1000.0)
            await asyncio.sleep(0.35)
            await ws.send_json({"cmd": "state", "state": "idle"})
        else:
            await ws.send_json({"cmd": "say", "text": spoken, "emote": emote or "neutral",
                                "speaking_ms": max(1600, min(12000, len(spoken) * 55))})
        history.append({"role": "assistant", "content": spoken})
        log_turn(text, spoken)
        for d, ms in moves:
            await ws.send_json({"cmd": "move", "dir": d, "ms": ms})
        return spoken, len(moves), emote

    prod = asyncio.create_task(producer())
    cons = asyncio.create_task(consumer())
    await asyncio.gather(prod, cons)
    result = cons.result()
    spoken, n_moves, emote = result
    print(f"[llm] {spoken!r} emote={emote} moves={n_moves} (streaming)")
    return spoken, n_moves, emote


# ------------------------------------------------------------------ obrada iskaza
async def process_utterance(ws, pcm_bytes: bytes, history: list, require_wake: bool):
    await ws.send_json({"cmd": "state", "state": "thinking"})
    text = await asyncio.to_thread(transcribe, pcm_bytes)
    print(f"[stt] {text!r} (require_wake={require_wake})")

    if require_wake:
        question = strip_wake(text)
        if question is None:
            print("[wake] nije prepoznat 'hej remi' - ignorišem")
            await ws.send_json({"cmd": "state", "state": "idle"})
            return
        text = question

    blocked = check_blocked()
    if blocked:
        spoke = BLOCK_TEXTS[blocked]
        pcm_tts = await asyncio.to_thread(tts_cached, spoke, f"block_{blocked}")
        await send_say(ws, spoke, "sleepy", pcm_tts)
        return

    if not text:
        spoke = "Hej! Tu sam!"
        pcm_tts = await asyncio.to_thread(tts_cached, spoke, "wake_greeting") if TTS_ENABLED else b""
        await send_say(ws, spoke, "happy", pcm_tts)
        add_usage(seconds=3.0, wakes=1)
        return

    add_usage(wakes=1)
    await send_ack(ws)

    t_ans = time.monotonic()
    spoken, n_moves, emote = await run_streaming_answer(ws, text, history)
    dur_s = time.monotonic() - t_ans
    add_usage(seconds=dur_s + 4.0, turns=1)

    asyncio.create_task(asyncio.to_thread(memory_update, text, spoken))


# ------------------------------------------------------------------ FastAPI
app = FastAPI(title="Remi")


@app.on_event("startup")
async def _startup():
    asyncio.get_event_loop().run_in_executor(None, warm_tts_cache)


@app.get("/health")
async def health():
    return {"ok": True, "llm": bool(LLM_BASE), "model": LLM_MODEL,
            "tts": TTS_ENGINE if TTS_ENABLED else "none", "piper": PIPER_MODEL.exists(),
            "styletts": STYLETTS_WORKER.exists() and STYLETTS_PY.exists()}


@app.get("/stats")
async def stats(token: str = ""):
    # /stats je osetljiv (poslednja pitanja deteta): traži token kad je server izložen (Funnel)
    if WS_TOKEN and token != WS_TOKEN:
        raise HTTPException(status_code=403, detail="Nedostaje ili pogresan token")
    cfg = parental_cfg()
    u = usage_today()
    lim = int(cfg.get("daily_limit_min", 0) or 0)
    return {
        "date": _today(),
        "seconds_used": u["seconds"],
        "turns": u["turns"],
        "wakes": u["wakes"],
        "daily_limit_min": lim,
        "remaining_min": max(0.0, lim - u["seconds"] / 60.0) if lim > 0 else None,
        "bedtime": {"start": cfg.get("bedtime_start"), "end": cfg.get("bedtime_end")},
        "blocked": check_blocked(),
        "recent": recent_questions(10),
    }


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    authed = False
    history: list[dict] = []
    pcm = bytearray()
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

                if data.get("hello") == "remi":
                    if WS_TOKEN and data.get("token") != WS_TOKEN:
                        await ws.close(code=4401)
                        break
                    authed = True
                    print("[ws] REMI autentikovan")
                    continue

                if not authed:
                    continue

                # Firmware v4 salje {"cmd":"wake_start"|"wake_end"|...}, stariji
                # klijenti {"wake_start":true}; prihvatamo oba oblika.
                _cmd = data.get("cmd") if isinstance(data.get("cmd"), str) else ""
                if data.get("wake_start") or data.get("wake_cancel") or _cmd in ("wake_start", "wake_cancel"):
                    pcm.clear()
                    continue
                if data.get("wake_end") or _cmd == "wake_end":
                    await process_utterance(ws, bytes(pcm), history, require_wake=True)
                    pcm.clear()
                    continue
                if data.get("end") or _cmd == "end":
                    await process_utterance(ws, bytes(pcm), history, require_wake=False)
                    pcm.clear()
                    continue
                if data.get("reset") or _cmd == "reset":
                    history.clear()
                    pcm.clear()
                continue

            if "bytes" in msg and msg["bytes"] and authed:
                if len(pcm) < 16000 * 2 * 20:
                    pcm.extend(msg["bytes"])
    except WebSocketDisconnect:
        pass
    finally:
        print("[ws] REMI diskonektovan")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8770)
