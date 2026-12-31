"""STT (govor -> tekst) preko faster-whisper (lokalno, CPU/GPU)."""

from __future__ import annotations

import io
import threading

import numpy as np

from .i18n import current_language, set_language, tr


def decode_audio_bytes(data: bytes, sampling_rate: int = 16000) -> np.ndarray:
    """WAV/MP3/M4A/OGG/FLAC bajtovi -> mono 16 kHz float32 niz (PyAV).

    Ne koristimo faster_whisper.audio.decode_audio: on prosledjuje `metadata_errors`
    kwarg za av.open, koji puca na PyAV >= 19 (TypeError). PyAV je vec zavisnost
    faster-whisper-a, pa dekodiramo direktno preko av.open(io.BytesIO(...)).
    """
    import av

    resampler = av.audio.resampler.AudioResampler(
        format="s16", layout="mono", rate=sampling_rate
    )
    chunks: list[np.ndarray] = []
    with av.open(io.BytesIO(data), mode="r") as container:
        if not container.streams.audio:
            raise RuntimeError("Audio fajl nema audio strim")
        for frame in container.decode(audio=0):
            out = resampler.resample(frame)
            if not isinstance(out, (list, tuple)):
                out = [out]
            for f in out:
                if f is not None:
                    chunks.append(f.to_ndarray().reshape(-1))
        # isprazni resampler (poslednji odsecak)
        out = resampler.resample(None)
        if out:
            if not isinstance(out, (list, tuple)):
                out = [out]
            for f in out:
                if f is not None:
                    chunks.append(f.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    raw = np.concatenate(chunks).astype(np.float32)
    return raw / 32768.0


class STT:
    """Lazy wrapper oko faster-whisper modela; cita config.stt.* u vreme poziva."""

    def __init__(self, config, paths):
        self.config = config
        self.paths = paths
        self._model = None
        self._model_key: tuple | None = None
        self._use_cpu = False          # device="auto" je pao na GPU -> trajno CPU za ovaj proces
        self._lock = threading.Lock()
        self._prep_lock = threading.Lock()
        self._prep_thread: threading.Thread | None = None
        self._prep_state: dict = {
            "active": False, "model": "", "ready": False, "error": None, "message": "",
        }

    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
        except Exception:  # noqa: BLE001
            return False
        return True

    def _get_model(self):
        cfg = self.config.stt
        device = (cfg.device or "auto").strip()
        compute_type = (cfg.compute_type or "int8").strip()
        if device.lower() == "auto" and self._use_cpu:
            device, compute_type = "cpu", "int8"
        key = (cfg.model, device, compute_type)
        with self._lock:
            if self._model is not None and self._model_key == key:
                return self._model
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise RuntimeError(
                    tr("faster-whisper nije instaliran (pip install 'remi-os[stt]')", "faster-whisper is not installed (pip install 'remi-os[stt]')")
                ) from exc
            try:
                self.paths.whisper_dir.mkdir(parents=True, exist_ok=True)
                model = WhisperModel(
                    cfg.model,
                    device=device,
                    compute_type=compute_type,
                    download_root=str(self.paths.whisper_dir),
                )
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    tr(f"Whisper model '{cfg.model}' nije moguce ucitati: {exc}", f"Whisper model '{cfg.model}' could not be loaded: {exc}")
                ) from exc
            self._model = model
            self._model_key = key
            return model

    def _transcribe_model(self, model, audio, language) -> str:
        segments, _info = model.transcribe(audio, language=language, beam_size=5)
        return " ".join(seg.text for seg in segments).strip()

    def _transcribe_with_fallback(self, audio_factory, language: str | None) -> str:
        """Pozovi model sa datim audio objektom; kod device='auto' pad GPU puta -> CPU."""
        device = (self.config.stt.device or "auto").strip().lower()
        try:
            return self._transcribe_model(self._get_model(), audio_factory(), language)
        except Exception as exc:  # noqa: BLE001
            if device != "auto":
                raise
            print("[stt] auto uredjaj nije uspeo, prelazim na CPU:", repr(exc)[:180])
            self._use_cpu = True
            return self._transcribe_model(self._get_model(), audio_factory(), language)

    def transcribe(self, pcm_bytes: bytes) -> str:
        """16 kHz int16 mono -> tekst (jezik iz config.stt.language).

        Ako je device="auto" i GPU put pukne (npr. nedostaje libcublas na Windows/Linux
        mašini sa NVIDIA drajverom a bez CUDA runtime-a), automatski prelazimo na CPU.
        """
        if not pcm_bytes:
            return ""
        language = (self.config.stt.language or "").strip() or None
        audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        return self._transcribe_with_fallback(lambda: audio, language)

    def transcribe_file(self, data: bytes, language: str | None = None) -> str:
        """Proizvoljan audio fajl (wav/mp3/m4a/ogg/flac...) -> tekst.

        Dekodiranje (resample na 16 kHz mono) radi PyAV (decode_audio_bytes); koristi se za
        OpenAI `/v1/audio/transcriptions` adapter. `language` je opciona (npr. "sr"/"en");
        ako nije data, uzima se config.stt.language (prazno = auto-detect).
        """
        if not data:
            return ""
        lang = (language or self.config.stt.language or "").strip() or None
        audio = decode_audio_bytes(data)
        if audio.size == 0:
            return ""
        return self._transcribe_with_fallback(lambda: audio, lang)

    # ------------------------------------------------------------------ priprema modela (wizard)
    def _download_from_hub(self, model_name: str) -> str:
        """Preuzmi faster-whisper model u paths.whisper_dir (blokirajuce). Testovi ovo monkeypatchuju."""
        try:
            from faster_whisper.utils import download_model
        except ImportError as exc:
            raise RuntimeError(tr("faster-whisper nije instaliran (pip install 'remi-os[stt]')", "faster-whisper is not installed (pip install 'remi-os[stt]')")) from exc
        self.paths.whisper_dir.mkdir(parents=True, exist_ok=True)
        return str(download_model(model_name, cache_dir=str(self.paths.whisper_dir)))

    def is_ready(self) -> bool:
        """Da li je izabrani STT model vec u lokalnom kesu (ne dira mrezu)?"""
        try:
            from faster_whisper.utils import download_model
            download_model(self.config.stt.model, cache_dir=str(self.paths.whisper_dir), local_files_only=True)
            return True
        except Exception:  # noqa: BLE001
            return False

    def prepare_status(self) -> dict:
        with self._prep_lock:
            return dict(self._prep_state)

    def start_prepare(self) -> bool:
        """Pokreni preuzimanje STT modela u pozadini; True ako je novo preuzimanje pocelo."""
        model_name = self.config.stt.model
        with self._prep_lock:
            if self._prep_state.get("active"):
                return False
            if self.is_ready():
                self._prep_state = {
                    "active": False, "model": model_name, "ready": True,
                    "error": None, "message": tr("STT model je vec preuzet.", "The STT model is already downloaded."),
                }
                return False
            self._prep_state = {
                "active": True, "model": model_name, "ready": False,
                "error": None, "message": tr("Preuzimam STT model (faster-whisper)...", "Downloading the STT model (faster-whisper)..."),
            }
            lang = current_language()
            self._prep_thread = threading.Thread(
                target=self._prepare_worker, args=(model_name, lang), daemon=True, name="remi-stt-prepare"
            )
            self._prep_thread.start()
            return True

    def _prepare_worker(self, model_name: str, lang: str | None = None) -> None:
        set_language(lang or current_language())
        try:
            self._download_from_hub(model_name)
            with self._prep_lock:
                self._prep_state.update(
                    active=False, ready=True, error=None,
                    message=tr("STT model je preuzet.", "The STT model is downloaded."),
                )
        except Exception as exc:  # noqa: BLE001
            with self._prep_lock:
                self._prep_state.update(
                    active=False, ready=False,
                    error=str(exc)[:300],
                    message=tr("Greska pri preuzimanju STT modela.", "Error while downloading the STT model."),
                )

    def wait_prepare(self, timeout: float | None = None) -> None:
        t = self._prep_thread
        if t is not None:
            t.join(timeout)
