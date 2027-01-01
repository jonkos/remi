"""Katalog glasova (Piper) i preuzimanje glasa za izabrani jezik robota.

Podrazumevani glasovi po jeziku (svi medium, ~63-77 MB, offline):
- sr: sr_RS-serbski_institut-medium (pakuje se uz aplikaciju)
- en: en_US-amy-medium
- es: es_ES-davefx-medium
- de: de_DE-thorsten-high (visok kvalitet, CC0)
- fr: fr_FR-siwis-medium

U frozen paketima sr/en/es glasovi su spakovani; de/fr (i bilo koji glas koji
fali) wizard preuzme preko ``VoiceManager``.

U frozen paketima sva tri glasa su spakovana; u dev/venv instalaciji wizard
preuzme glas koji fali preko ``VoiceManager`` (isti downloader kao GGUF modeli).
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from .i18n import current_language, set_language, tr
from .llm.downloader import DownloadCancelled, DownloadError, download_file
from .paths import AppPaths

# ---------------------------------------------------------------------------
# Katalog (pinovani HF URL-ovi + SHA-256 + velicina; HF LFS oid = SHA-256)
# ---------------------------------------------------------------------------
VOICES: dict[str, dict[str, Any]] = {
    "sr_RS-serbski_institut-medium": {
        "language": "sr",
        "label": "Serbian (Serbia)",
        "files": [
            {
                "filename": "sr_RS-serbski_institut-medium.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/sr/sr_RS/serbski_institut/medium/sr_RS-serbski_institut-medium.onnx",
                "sha256": "3141d26d3c56fbfadf237385016e085a4cbf400d3aa0e198ea1edd38cc6ec3aa",
                "size": 76753841,
            },
            {
                "filename": "sr_RS-serbski_institut-medium.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/sr/sr_RS/serbski_institut/medium/sr_RS-serbski_institut-medium.onnx.json",
                "sha256": "6ac8397fd5e8459112635f6a02793d580e8106f403e6a9e69c965a9cd29f1017",
                "size": 6385,
            },
        ],
    },
    "en_US-amy-medium": {
        "language": "en",
        "label": "English (United States)",
        "files": [
            {
                "filename": "en_US-amy-medium.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx",
                "sha256": "cf9ccdec59f05adee47173f6fb4d89e8b0c5f30c178748d2572fe4efd1d2724c",
                "size": 63221984,
            },
            {
                "filename": "en_US-amy-medium.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json",
                "sha256": "27490c2197e3e7b566b051fc0b1dae21200e72b44c209731419effdbbe0789e5",
                "size": 6289,
            },
        ],
    },
    "es_ES-davefx-medium": {
        "language": "es",
        "label": "Spanish (Spain)",
        "files": [
            {
                "filename": "es_ES-davefx-medium.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx",
                "sha256": "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
                "size": 63221984,
            },
            {
                "filename": "es_ES-davefx-medium.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx.json",
                "sha256": "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256",
                "size": 6175,
            },
        ],
    },
    "de_DE-thorsten-high": {
        "language": "de",
        "label": "German (Germany)",
        "files": [
            {
                "filename": "de_DE-thorsten-high.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx",
                "sha256": "9df1c43c61149ef9b39e618e2b861fbe41e1fcea9390b2dac62e8761573ea4f1",
                "size": 113895201,
            },
            {
                "filename": "de_DE-thorsten-high.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE/thorsten/high/de_DE-thorsten-high.onnx.json",
                "sha256": "6de734444e4c3f9e33b7ebe2746dbc19b71e85f613e79c65acf623200b99a76a",
                "size": 4875,
            },
        ],
    },
    "fr_FR-siwis-medium": {
        "language": "fr",
        "label": "French (France)",
        "files": [
            {
                "filename": "fr_FR-siwis-medium.onnx",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx",
                "sha256": "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef",
                "size": 63221984,
            },
            {
                "filename": "fr_FR-siwis-medium.onnx.json",
                "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx.json",
                "sha256": "3b3efdbcdcae930c40d8255527170ec5c87bf05e510b67f53d75fd028df40f43",
                "size": 6369,
            },
        ],
    },
}


class VoiceError(RuntimeError):
    """Greska kod preuzimanja glasa (poruka je za korisnika)."""


class VoiceManager:
    """Preuzimanje Piper glasa u pozadinskom thread-u (jedan aktivni download)."""

    def __init__(self, paths: AppPaths):
        self.paths = paths
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._state: dict[str, Any] = {
            "voice": "",
            "active": False,
            "done_bytes": 0,
            "total_bytes": 0,
            "percent": 0.0,
            "error": None,
            "message": "",
        }

    # ------------------------------------------------------------------ upiti
    def get_voice(self, voice_id: str) -> dict[str, Any]:
        info = VOICES.get((voice_id or "").strip())
        if info is None:
            raise VoiceError(tr(f"Nepoznat glas: {voice_id}", f"Unknown voice: {voice_id}"))
        return info

    def voice_path(self, voice_id: str) -> Path:
        info = self.get_voice(voice_id)
        return self.paths.piper_dir / info["files"][0]["filename"]

    def _missing_files(self, voice_id: str) -> list[dict[str, Any]]:
        """Fajlovi glasa kojih nema (ili su pogresne velicine) u piper_dir."""
        info = self.get_voice(voice_id)
        missing = []
        for f in info["files"]:
            p = self.paths.piper_dir / f["filename"]
            try:
                ok = p.is_file() and p.stat().st_size == int(f["size"])
            except OSError:
                ok = False
            if not ok:
                missing.append(f)
        return missing

    def is_ready(self, voice_id: str) -> bool:
        try:
            return not self._missing_files(voice_id)
        except VoiceError:
            return False

    def status(self, voice_id: str | None = None) -> dict[str, Any]:
        """Status glasa: ``voice_id`` je trazeni glas (npr. podrazumevani za jezik robota).

        Ako je download za taj glas u toku, vraca progres; ako je vec preuzet
        (ili je u paketu) vraca ``ready=True``; inace ``ready=False``.
        """
        vid = (voice_id or "").strip()
        with self._lock:
            st = dict(self._state)
        if vid and st.get("voice") == vid and st.get("active"):
            st["language"] = VOICES.get(vid, {}).get("language", "")
            st["ready"] = False
            return st
        ready = bool(vid) and self.is_ready(vid)
        out: dict[str, Any] = {
            "voice": vid,
            "language": VOICES.get(vid, {}).get("language", ""),
            "active": False,
            "done_bytes": 0,
            "total_bytes": 0,
            "percent": 100.0 if ready else 0.0,
            "error": None,
            "message": "",
            "ready": ready,
        }
        if ready:
            out["message"] = tr("Glas je spreman.", "Voice is ready.")
        elif vid in VOICES:
            out["message"] = tr("Glas nije preuzet.", "Voice is not downloaded.")
            if st.get("voice") == vid and st.get("error"):
                out["error"] = st["error"]
                out["message"] = st.get("message") or out["message"]
        return out

    # ------------------------------------------------------------------ akcije
    def start(self, voice_id: str) -> bool:
        """Pokreni preuzimanje glasa; vrati True ako je novi download poceo."""
        voice_id = (voice_id or "").strip()
        info = self.get_voice(voice_id)
        files = self._missing_files(voice_id)
        if not files:
            return False
        old_thread = None
        with self._lock:
            if self._state.get("active"):
                if self._state.get("voice") == voice_id:
                    return False
                # Drugi glas se trenutno skida: otkazi ga i preuzmi izabrani.
                self._cancel.set()
                old_thread = self._thread
        if old_thread is not None:
            old_thread.join(timeout=10)
        with self._lock:
            if self._state.get("active"):
                raise VoiceError(tr("Drugo preuzimanje je vec u toku.", "Another download is already running."))
            total = sum(int(f["size"]) for f in files)
            self._cancel = threading.Event()
            cancel = self._cancel
            self._state = {
                "voice": voice_id,
                "active": True,
                "done_bytes": 0,
                "total_bytes": total,
                "percent": 0.0,
                "error": None,
                "message": tr("Preuzimam glas...", "Downloading the voice..."),
            }
            lang = current_language()
            self._thread = threading.Thread(
                target=self._run, args=(voice_id, files, lang, cancel), daemon=True,
                name=f"remi-voice-{voice_id}",
            )
            self._thread.start()
            return True

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t is not None:
            t.join(timeout)

    # ------------------------------------------------------------------ worker
    def _run(self, voice_id: str, files: list[dict[str, Any]], lang: str | None = None,
             cancel: threading.Event | None = None) -> None:
        set_language(lang or current_language())
        info = VOICES[voice_id]
        offset = 0
        try:
            self.paths.piper_dir.mkdir(parents=True, exist_ok=True)
            for f in files:
                dest = self.paths.piper_dir / f["filename"]

                def on_progress(done: int, total: int | None, off: int = offset, size: int = int(f["size"])) -> None:
                    with self._lock:
                        done_all = off + done
                        total_all = self._state.get("total_bytes") or total
                        self._state["done_bytes"] = done_all
                        self._state["percent"] = round(min(100.0, done_all * 100.0 / total_all), 1) if total_all else 0.0

                download_file(
                    f["url"], dest, sha256=f["sha256"], expected_size=int(f["size"]),
                    progress=on_progress, cancel_event=cancel,
                )
                offset += int(f["size"])
            with self._lock:
                self._state.update(
                    active=False, done_bytes=self._state.get("total_bytes", offset),
                    percent=100.0, error=None,
                    message=tr("Glas je preuzet.", "The voice is downloaded."),
                )
        except DownloadCancelled:
            with self._lock:
                self._state.update(
                    active=False, error=None,
                    message=tr("Preuzimanje je otkazano.", "The download was cancelled."),
                )
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self._state.update(
                    active=False, error=str(exc)[:300],
                    message=tr("Greska pri preuzimanju glasa.", "Error while downloading the voice."),
                )


def default_voice_for(language: object) -> str:
    from .robot_language import voice_for_language

    return voice_for_language(language)
