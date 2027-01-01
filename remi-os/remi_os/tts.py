"""TTS (tekst -> 16 kHz s16le mono PCM): Piper (offline, glavni), StyleTTS2 (opciono), espeak-ng (fallback).

Ne koristi edge-tts/gTTS (nezvanicni/licencno sporni za komercijalni paket).
"""

from __future__ import annotations

import atexit
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import wave
from pathlib import Path

import numpy as np

from .paths import bundled_bin_dir
from .robot_language import espeak_voice_for_language, get_robot_language, voice_for_language

SAMPLE_RATE = 16000

# Srpske fraze ostaju kao modulski konstante (kompatibilnost); TTS/engine biraju
# fraze po jeziku robota preko ``get_robot_language(config.robot.language)``.
_SR_INFO = get_robot_language("sr")
ACK_TEXTS = list(_SR_INFO["ack_texts"])
WAKE_GREETING = str(_SR_INFO["wake_greeting"])
BLOCK_TEXTS = dict(_SR_INFO["block_texts"])

_TTS_CHARS = re.compile(
    r"[^\w\s.,!?;:()\-\u2013\u2014\u2026\u201e\u201c\u201d\u2018\u2019\u00e1\u00e9\u00ed\u00f3\u00fa\u00fd\u010d\u0107\u0161\u017e\u0111\u00f0]",
    re.UNICODE,
)


def clean_for_tts(text: str) -> str:
    """Ukloni emodzije i cudne znake pre TTS-a; prazno ako nema slova."""
    t = _TTS_CHARS.sub(" ", text or "")
    t = re.sub(r"\s+", " ", t).strip(" ,;:")
    if not re.search(r"[^\W\d_]", t):
        return ""
    return t


def _creation_flags() -> int:
    if sys.platform == "win32":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


def find_ffmpeg() -> str | None:
    """ffmpeg iz paketa (bin/) pa tek onda sa PATH-a."""
    names = ["ffmpeg.exe", "ffmpeg"] if sys.platform == "win32" else ["ffmpeg"]
    for name in names:
        p = bundled_bin_dir() / name
        try:
            if p.is_file():
                return str(p)
        except OSError:
            pass
    return shutil.which("ffmpeg")


def _resample_pcm16(raw: bytes, in_rate: int, out_rate: int = SAMPLE_RATE) -> bytes:
    """Mono s16le iz in_rate -> out_rate (ffmpeg ako postoji, inace numpy)."""
    if not raw:
        return b""
    if in_rate == out_rate:
        return raw
    ff = find_ffmpeg()
    if ff:
        try:
            proc = subprocess.run(
                [ff, "-hide_banner", "-loglevel", "error",
                 "-f", "s16le", "-ar", str(in_rate), "-ac", "1", "-i", "pipe:0",
                 "-f", "s16le", "-ac", "1", "-ar", str(out_rate), "pipe:1"],
                input=raw, capture_output=True, timeout=60, creationflags=_creation_flags(),
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout
        except Exception as exc:  # noqa: BLE001
            print("[tts] ffmpeg resample greska:", repr(exc)[:160])
    # numpy fallback (linearna interpolacija)
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return b""
    n_out = max(1, int(round(len(samples) * out_rate / float(in_rate))))
    if len(samples) == 1:
        out = np.repeat(samples, n_out)
    else:
        x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        out = np.interp(x_new, x_old, samples)
    return np.clip(out, -32768, 32767).astype(np.int16).tobytes()


def _decode_wav_to_pcm16k(data: bytes) -> bytes:
    """WAV -> 16 kHz s16le mono (stdlib wave, ffmpeg fallback za druge formate)."""
    if not data:
        return b""
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            if w.getsampwidth() == 2 and w.getnchannels() == 1:
                raw = w.readframes(w.getnframes())
                return _resample_pcm16(raw, int(w.getframerate()))
    except Exception:  # noqa: BLE001
        pass
    ff = find_ffmpeg()
    if not ff:
        return b""
    try:
        proc = subprocess.run(
            [ff, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
             "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"],
            input=data, capture_output=True, timeout=60, creationflags=_creation_flags(),
        )
        if proc.returncode == 0:
            return proc.stdout
    except Exception as exc:  # noqa: BLE001
        print("[tts] ffmpeg decode greska:", repr(exc)[:160])
    return b""


def _find_espeak() -> str | None:
    for name in ("espeak-ng", "espeak-ng.exe", "espeak", "espeak.exe"):
        found = shutil.which(name)
        if found:
            return found
    for name in ("espeak-ng.exe", "espeak-ng"):
        p = bundled_bin_dir() / name
        try:
            if p.is_file():
                return str(p)
        except OSError:
            pass
    return None


class TTS:
    """TTS lanac (engine iz config.tts.engine, uvek fallback piper -> espeak)."""

    def __init__(self, config, paths):
        self.config = config
        self.paths = paths
        self._cache: dict[str, bytes] = {}
        self._lock = threading.RLock()
        self._piper = None
        self._piper_key: str | None = None
        self._styletts_proc: subprocess.Popen | None = None
        atexit.register(self.shutdown)

    def language(self) -> str:
        return get_robot_language(getattr(self.config.robot, "language", "en"))["language"]

    def language_info(self) -> dict:
        return get_robot_language(getattr(self.config.robot, "language", "en"))

    # ------------------------------------------------------------------ piper
    def find_piper_model(self) -> Path | None:
        voice = (self.config.tts.voice or voice_for_language(self.language())).strip()
        if not voice:
            return None
        name = voice if voice.endswith(".onnx") else f"{voice}.onnx"
        p = self.paths.piper_dir / name
        return p if p.is_file() else None

    def _piper_available(self) -> bool:
        if self.find_piper_model() is None:
            return False
        try:
            import piper_tts  # noqa: F401

            return True
        except ImportError:
            try:
                import piper  # noqa: F401

                return True
            except ImportError:
                return False

    def _load_piper(self):
        path = self.find_piper_model()
        if path is None:
            return None
        try:
            try:
                from piper_tts import PiperVoice  # piper-tts >= 1.9
            except ImportError:
                from piper import PiperVoice  # stariji paket
        except Exception:  # noqa: BLE001
            return None
        key = str(path)
        with self._lock:
            if self._piper is not None and self._piper_key == key:
                return self._piper
            try:
                self._piper = PiperVoice.load(key)
                self._piper_key = key
            except Exception as exc:  # noqa: BLE001
                print("[tts] piper load greska:", repr(exc)[:160])
                self._piper = None
            return self._piper

    def _synth_piper(self, text: str) -> bytes:
        voice = self._load_piper()
        if voice is None:
            return b""
        try:
            chunks = list(voice.synthesize(text))
        except Exception as exc:  # noqa: BLE001
            print("[tts] piper synth greska:", repr(exc)[:160])
            return b""
        if not chunks:
            return b""
        sr = int(getattr(chunks[0], "sample_rate", 22050) or 22050)
        raw = b"".join(bytes(c.audio_int16_bytes) for c in chunks if c.audio_int16_bytes)
        return _resample_pcm16(raw, sr)

    # ------------------------------------------------------------------ espeak
    def _synth_espeak(self, text: str) -> bytes:
        exe = _find_espeak()
        if not exe:
            return b""
        try:
            proc = subprocess.run(
                [exe, "-v", espeak_voice_for_language(self.language()), "-s", "150", "--stdout", text],
                capture_output=True, timeout=30, creationflags=_creation_flags(),
            )
        except Exception as exc:  # noqa: BLE001
            print("[tts] espeak greska:", repr(exc)[:160])
            return b""
        if proc.returncode != 0 or not proc.stdout:
            return b""
        return _decode_wav_to_pcm16k(proc.stdout)

    # ------------------------------------------------------------------ styletts2
    def _styletts_worker(self):
        with self._lock:
            p = self._styletts_proc
            if p is not None and p.poll() is None:
                return p
            worker = self.paths.styletts_dir / "remi_styletts_worker.py"
            if not worker.is_file():
                return None
            py = os.environ.get("REMI_STYLETTS_PYTHON", "").strip()
            if not py:
                cands = [
                    self.paths.styletts_dir / "venv" / "Scripts" / "python.exe",
                    self.paths.styletts_dir / "venv" / "bin" / "python",
                ]
                for c in cands:
                    if c.is_file():
                        py = str(c)
                        break
            if not py or not Path(py).is_file():
                return None
            try:
                self._styletts_proc = subprocess.Popen(
                    [py, str(worker)], cwd=str(self.paths.styletts_dir),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, creationflags=_creation_flags(),
                )
            except Exception as exc:  # noqa: BLE001
                print("[tts] styletts start greska:", repr(exc)[:160])
                self._styletts_proc = None
                return None
            line = self._styletts_proc.stdout.readline()
            if not line:
                self._styletts_proc = None
                return None
            return self._styletts_proc

    def _synth_styletts(self, text: str) -> bytes:
        p = self._styletts_worker()
        if p is None:
            return b""
        try:
            p.stdin.write(json.dumps({"text": text, "voice": self.config.tts.voice or "dragana"}) + "\n")
            p.stdin.flush()
            line = p.stdout.readline()
            if not line:
                return b""
            r = json.loads(line)
            if not r.get("ok"):
                print("[tts] styletts greska:", r.get("error"))
                return b""
            return base64.b64decode(r["pcm_b64"])
        except Exception as exc:  # noqa: BLE001
            print("[tts] styletts greska:", repr(exc)[:160])
            return b""

    # ------------------------------------------------------------------ javno
    def synth(self, text: str) -> bytes:
        """Sintetizuj tekst -> 16 kHz s16le mono PCM (b'' ako nista ne uspe)."""
        if not text or not text.strip():
            return b""
        engine = (self.config.tts.engine or "none").strip().lower()
        if engine == "none":
            return b""
        first = {"piper": ["piper"], "espeak": ["espeak"], "styletts": ["styletts"]}.get(engine, [engine])
        chain = first + ["piper", "espeak"]
        seen: set[str] = set()
        for eng in chain:
            if eng in seen:
                continue
            seen.add(eng)
            pcm = b""
            try:
                if eng == "piper":
                    pcm = self._synth_piper(text)
                elif eng == "espeak":
                    pcm = self._synth_espeak(text)
                elif eng == "styletts":
                    pcm = self._synth_styletts(text)
            except Exception as exc:  # noqa: BLE001
                print(f"[tts] {eng} greska:", repr(exc)[:160])
            if pcm:
                return pcm
            if eng != "espeak":
                print(f"[tts] {eng} nije uspeo -> sledeci u lancu")
        return b""

    def cached(self, text: str, key: str | None = None) -> bytes:
        # Jezik je deo ključa: posle promene jezika robota ne vraćamo stari keš.
        k = f"{self.language()}:{key or text}"
        with self._lock:
            hit = self._cache.get(k)
        if hit is not None:
            return hit
        pcm = self.synth(text)
        if pcm:
            with self._lock:
                self._cache[k] = pcm
        return pcm

    def warm(self) -> None:
        """Sinhrono: pripremi keš za ceste kratke fraze (na jeziku robota)."""
        try:
            info = self.language_info()
            for i, t in enumerate(info["ack_texts"]):
                self.cached(t, f"ack{i}")
            self.cached(info["wake_greeting"], "wake_greeting")
            for k, t in info["block_texts"].items():
                self.cached(t, f"block_{k}")
        except Exception as exc:  # noqa: BLE001
            print("[tts] warm greska:", repr(exc)[:160])

    def info(self) -> dict:
        return {
            "engine": (self.config.tts.engine or "none"),
            "language": self.language(),
            "voice": (self.config.tts.voice or voice_for_language(self.language())),
            "piper": self._piper_available(),
            "styletts": (self.paths.styletts_dir / "remi_styletts_worker.py").is_file(),
            "espeak": _find_espeak() is not None,
            "ffmpeg": find_ffmpeg(),
            "cache": len(self._cache),
        }

    def shutdown(self) -> None:
        p = self._styletts_proc
        self._styletts_proc = None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
            except Exception:  # noqa: BLE001
                pass
