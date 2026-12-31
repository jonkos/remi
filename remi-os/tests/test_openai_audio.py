"""Testovi za OpenAI Audio API adapter (/v1/audio/transcriptions i /v1/audio/speech)."""

from __future__ import annotations

import io
import shutil
import wave

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app, pcm_to_wav
from remi_os.paths import AppPaths
from remi_os.runtime import build_runtime


@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.save(paths)
    return rt


@pytest.fixture()
def client(runtime):
    app = create_app(runtime)
    with TestClient(app) as c:
        yield c


def _fake_stt(runtime, text="Zdravo iz STT-a", seen=None):
    runtime.engine.stt.available = lambda: True

    def fake_transcribe_file(data, language=None):
        if seen is not None:
            seen.append(("transcribe_file", len(data), language))
        return text

    runtime.engine.stt.transcribe_file = fake_transcribe_file


def _fake_tts(runtime, pcm, seen=None):
    def fake_synth(text):
        if seen is not None:
            seen.append(("synth", text))
        return pcm

    runtime.engine.tts.synth = fake_synth


def test_transcriptions_require_token(client, runtime):
    _fake_stt(runtime)
    r = client.post("/v1/audio/transcriptions", files={"file": ("a.wav", b"RIFF....", "audio/wav")})
    assert r.status_code == 401


def test_transcriptions_json_and_text(client, runtime):
    seen = []
    _fake_stt(runtime, "Zdravo mali", seen)
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    audio = b"RIFF" + b"\x00" * 100
    r = client.post(
        "/v1/audio/transcriptions", headers=h,
        files={"file": ("snimak.wav", audio, "audio/wav")},
    )
    assert r.status_code == 200
    assert r.json() == {"text": "Zdravo mali"}
    assert seen[-1] == ("transcribe_file", len(audio), None)

    # language iz forme ide u STT, response_format=text vraca cist tekst
    seen_text = []
    _fake_stt(runtime, "Hello", seen_text)
    r = client.post(
        "/v1/audio/transcriptions", headers=h,
        files={"file": ("a.wav", audio, "audio/wav")},
        data={"language": "en", "response_format": "text"},
    )
    assert r.status_code == 200
    assert r.text == "Hello"
    assert r.headers["content-type"].startswith("text/plain")
    assert seen_text[-1][2] == "en"


def test_transcriptions_errors(client, runtime):
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    _fake_stt(runtime)
    # nema fajla
    assert client.post("/v1/audio/transcriptions", headers=h).status_code == 400
    # prazan fajl
    assert client.post(
        "/v1/audio/transcriptions", headers=h,
        files={"file": ("prazan.wav", b"", "audio/wav")},
    ).status_code == 400
    # STT nije instaliran
    runtime.engine.stt.available = lambda: False
    assert client.post(
        "/v1/audio/transcriptions", headers=h,
        files={"file": ("a.wav", b"RIFF", "audio/wav")},
    ).status_code == 503
    # nepodrzan response_format
    _fake_stt(runtime)
    assert client.post(
        "/v1/audio/transcriptions", headers=h,
        files={"file": ("a.wav", b"RIFF", "audio/wav")},
        data={"response_format": "srt"},
    ).status_code == 400


def test_speech_wav_and_pcm(client, runtime):
    pcm = b"\x10\x00\x20\x00" * 400  # 1600 semplova = 0.1 s
    seen = []
    _fake_tts(runtime, pcm, seen)
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    r = client.post("/v1/audio/speech", headers=h, json={"input": "Zdravo", "response_format": "wav"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/wav")
    with wave.open(io.BytesIO(r.content), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getframerate() == 16000
        assert w.getsampwidth() == 2
        assert w.readframes(w.getnframes()) == pcm
    assert seen[-1] == ("synth", "Zdravo")

    # podrazumevani format je wav (bez ffmpeg-a)
    r = client.post("/v1/audio/speech", headers=h, json={"input": "Zdravo"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/wav")

    r = client.post("/v1/audio/speech", headers=h, json={"input": "Zdravo", "response_format": "pcm"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/pcm")
    assert r.content == pcm


def test_speech_errors(client, runtime):
    _fake_tts(runtime, b"\x00\x00" * 10)
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    assert client.post("/v1/audio/speech", json={"input": "x"}).status_code == 401
    assert client.post("/v1/audio/speech", headers=h, json={}).status_code == 400
    assert client.post("/v1/audio/speech", headers=h, json={"input": "  "}).status_code == 400
    assert client.post(
        "/v1/audio/speech", headers=h, json={"input": "x", "response_format": "ogg"}
    ).status_code == 400
    assert client.post(
        "/v1/audio/speech", headers=h, json={"input": "x" * 5000}
    ).status_code == 400
    # TTS ne proizvodi zvuk -> 503
    _fake_tts(runtime, b"")
    assert client.post("/v1/audio/speech", headers=h, json={"input": "x"}).status_code == 503


def test_speech_mp3_requires_ffmpeg(client, runtime, monkeypatch):
    _fake_tts(runtime, b"\x00\x00" * 1600)
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    monkeypatch.setattr("remi_os.app.find_ffmpeg", lambda: None)
    r = client.post("/v1/audio/speech", headers=h, json={"input": "x", "response_format": "mp3"})
    assert r.status_code == 503
    assert "ffmpeg" in r.json()["detail"]


def test_speech_mp3_with_real_ffmpeg(client, runtime, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg nije instaliran na masini")
    _fake_tts(runtime, b"\x00\x00" * 1600)
    monkeypatch.setattr("remi_os.app.find_ffmpeg", lambda: ffmpeg)
    token = runtime.config.server.token
    h = {"Authorization": f"Bearer {token}"}
    r = client.post("/v1/audio/speech", headers=h, json={"input": "Zdravo", "response_format": "mp3"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/mpeg")
    assert len(r.content) > 100
    assert r.content[:3] == b"ID3" or r.content[:1] == b"\xff"


def test_audio_endpoints_from_lan_with_token(runtime):
    """LAN robot sa tokenom sme na /v1/audio/*; bez tokena 401."""
    _fake_stt(runtime, "Telefon")
    _fake_tts(runtime, b"\x01\x00" * 50)
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        assert lan.post("/v1/audio/speech", json={"input": "x"}).status_code == 401
        assert lan.post(
            "/v1/audio/speech", json={"input": "x"},
            headers={"Authorization": f"Bearer {token}"},
        ).status_code == 200
        r = lan.post(
            "/v1/audio/transcriptions",
            files={"file": ("a.wav", b"RIFF", "audio/wav")},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200 and r.json() == {"text": "Telefon"}


def test_pcm_to_wav_helper():
    wav = pcm_to_wav(b"\x01\x00" * 160)
    with wave.open(io.BytesIO(wav), "rb") as w:
        assert w.getframerate() == 16000
        assert w.getnchannels() == 1
        assert w.getnframes() == 160
