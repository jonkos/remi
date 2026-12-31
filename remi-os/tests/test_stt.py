"""Testovi za STT (preuzimanje modela, CPU fallback) bez pravih modela/mreze."""

from __future__ import annotations

import pytest

from remi_os.config import Config
from remi_os.paths import AppPaths
from remi_os.stt import STT


class FakeModel:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def transcribe(self, audio, language=None, beam_size=5):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
        return [], None


def _stt(tmp_path, device="auto"):
    paths = AppPaths(tmp_path / "RemiOS")
    paths.ensure()
    cfg = Config()
    cfg.stt.device = device
    return STT(cfg, paths)


def test_transcribe_falls_back_to_cpu(tmp_path, monkeypatch):
    stt = _stt(tmp_path)
    models = {"auto": FakeModel(fail=True), "cpu": FakeModel()}
    calls: list[str] = []

    def fake_get_model():
        dev = "cpu" if stt._use_cpu else "auto"
        calls.append(dev)
        return models[dev]

    monkeypatch.setattr(stt, "_get_model", fake_get_model)
    pcm = b"\x01\x00" * 100
    assert stt.transcribe(pcm) == ""
    assert stt._use_cpu is True
    assert calls == ["auto", "cpu"]
    # sledeci poziv ide direktno na CPU model (bez novog pokusaja GPU-a)
    assert stt.transcribe(pcm) == ""
    assert calls[-1] == "cpu"
    assert models["cpu"].calls == 2


def test_transcribe_explicit_gpu_failure_raises(tmp_path, monkeypatch):
    stt = _stt(tmp_path, device="cuda")
    monkeypatch.setattr(stt, "_get_model", lambda: FakeModel(fail=True))
    with pytest.raises(RuntimeError):
        stt.transcribe(b"\x01\x00" * 20)
    assert stt._use_cpu is False


def test_transcribe_empty_returns_empty(tmp_path):
    stt = _stt(tmp_path)
    assert stt.transcribe(b"") == ""


def test_transcribe_file_passes_decoded_audio_and_language(tmp_path, monkeypatch):
    stt = _stt(tmp_path)
    seen: list[tuple] = []

    class Model:
        def transcribe(self, audio, language=None, beam_size=5):
            seen.append((type(audio).__name__, getattr(audio, "shape", None), language))
            return [], None

    monkeypatch.setattr(stt, "_get_model", lambda: Model())
    monkeypatch.setattr("remi_os.stt.decode_audio_bytes", lambda data: __import__("numpy").zeros(1600, dtype="float32"))
    assert stt.transcribe_file(b"wav-lazni", language="en") == ""
    assert seen[-1] == ("ndarray", (1600,), "en")
    # bez eksplicitnog jezika koristi se config.stt.language
    stt.config.stt.language = "sr"
    stt.transcribe_file(b"wav-lazni")
    assert seen[-1][2] == "sr"
    assert stt.transcribe_file(b"") == ""
    assert len(seen) == 2


def test_decode_audio_bytes_wav_and_resample():
    import io
    import wave

    import numpy as np

    from remi_os.stt import decode_audio_bytes

    # 44.1 kHz stereo WAV -> mono 16 kHz float32 (oko 1600 semplova za 0.1 s)
    n = 4410
    t = np.arange(n) / 44100.0
    sig = (np.sin(2 * np.pi * 440 * t) * 12000).astype(np.int16)
    stereo = np.repeat(sig[:, None], 2, axis=1).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(stereo)
    arr = decode_audio_bytes(buf.getvalue())
    assert arr.dtype == np.float32
    assert arr.ndim == 1
    assert 1500 <= arr.size <= 1700, arr.size
    # signal nije tih (srednja amplituda > 0.05)
    assert float(np.abs(arr).mean()) > 0.05


def test_decode_audio_bytes_rejects_non_audio():
    from remi_os.stt import decode_audio_bytes

    with pytest.raises(Exception):
        decode_audio_bytes(b"ovo nije audio")


def test_prepare_stt_download_and_status(tmp_path, monkeypatch):
    stt = _stt(tmp_path)
    names: list[str] = []

    def fake_download(name):
        names.append(name)
        return str(stt.paths.whisper_dir)

    monkeypatch.setattr(stt, "is_ready", lambda: False)
    monkeypatch.setattr(stt, "_download_from_hub", fake_download)
    assert stt.start_prepare() is True
    stt.wait_prepare(10)
    assert names == ["small"]
    st = stt.prepare_status()
    assert st["active"] is False
    assert st["ready"] is True
    assert st["error"] is None
    assert st["model"] == "small"


def test_prepare_stt_error_is_reported(tmp_path, monkeypatch):
    stt = _stt(tmp_path)
    monkeypatch.setattr(stt, "is_ready", lambda: False)
    monkeypatch.setattr(stt, "_download_from_hub", lambda name: (_ for _ in ()).throw(RuntimeError("nema mreze")))
    assert stt.start_prepare() is True
    stt.wait_prepare(10)
    st = stt.prepare_status()
    assert st["active"] is False
    assert st["ready"] is False
    assert "nema mreze" in (st["error"] or "")


def test_is_ready_false_when_not_cached(tmp_path, monkeypatch):
    stt = _stt(tmp_path)
    try:
        import faster_whisper.utils as fwu
    except ImportError:
        pytest.skip("faster-whisper nije instaliran")
    monkeypatch.setattr(fwu, "download_model", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nema")))
    assert stt.is_ready() is False
