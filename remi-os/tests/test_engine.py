"""Testovi za engine.py / tts.py / stt.py (bez mreze i bez pravog LLM-a)."""

from __future__ import annotations

import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from remi_os.config import Config
from remi_os.engine import (
    RemiEngine,
    _hhmm,
    extract_moves,
    parse_emote,
    strip_tags,
    strip_wake,
)
from remi_os.paths import AppPaths
from remi_os.tts import clean_for_tts

VOICE_DIR = Path(os.environ.get("REMI_PIPER_VOICE_DIR", str(Path.home() / "remi-workspace" / "piper")))


class FakeLLM:
    def effective_base_url(self) -> str:
        return "http://127.0.0.1:9/v1"

    def effective_api_key(self) -> str:
        return "local"


def make_engine(tmp_path, tts_engine="none"):
    paths = AppPaths(tmp_path / "RemiOS")
    paths.ensure()
    cfg = Config()
    cfg.tts.engine = tts_engine
    # Podrazumevano tiho vreme (21:00-07:00) bi nocu blokiralo testove; iskljucimo ga.
    cfg.parental.bedtime_start = ""
    cfg.parental.bedtime_end = ""
    eng = RemiEngine(cfg, paths, FakeLLM())
    return cfg, paths, eng


def test_strip_wake_variants():
    assert strip_wake("Hej Remi, kako si?") == "kako si"
    assert strip_wake("hej rimi") == ""
    assert strip_wake("Hej Remi") == ""
    assert strip_wake("kako si danas") is None
    assert strip_wake("Remy, ispričaj priču") == "ispričaj priču"
    assert strip_wake("e remi") == ""


def test_tags_and_emotes():
    moves, emote, clean = extract_moves("<emote:happy> <move:forward:800> Ćao!")
    assert moves == [("forward", 800)]
    assert emote == "happy"
    assert clean == "Ćao!"
    assert parse_emote("<emote:LOVE>") == "love"
    assert parse_emote("nema") is None
    assert strip_tags("<emote:sad>Tužan sam.<move:left:100>") == "Tužan sam."


def test_clean_for_tts_strips_emojis():
    assert "😀" not in clean_for_tts("Zdravo 😀 svete!")
    assert clean_for_tts("... !!!") == ""


def test_hhmm():
    assert _hhmm("21:00") == 21 * 60
    assert _hhmm("07:30") == 7 * 60 + 30
    assert _hhmm("") is None
    assert _hhmm("xx") is None


def test_system_prompt_includes_memory(tmp_path):
    _cfg, paths, eng = make_engine(tmp_path)
    eng.save_memory({"child_name": "Mila", "age": "5", "interests": ["dinosauri"], "facts": ["ima mačku"]})
    sp = eng.system_prompt()
    assert "Mila" in sp
    assert "dinosauri" in sp
    assert "ima mačku" in sp


def test_system_prompt_does_not_crash_without_persona(tmp_path):
    _cfg, paths, eng = make_engine(tmp_path)
    if paths.persona_file.exists():
        paths.persona_file.unlink()
    assert eng.system_prompt().strip()


def test_usage_roundtrip(tmp_path):
    _cfg, paths, eng = make_engine(tmp_path)
    assert eng.usage_today() == {"seconds": 0.0, "turns": 0, "wakes": 0}
    eng.add_usage(seconds=12.5, turns=2, wakes=1)
    assert eng.usage_today() == {"seconds": 12.5, "turns": 2, "wakes": 1}
    eng2 = RemiEngine(_cfg, paths, FakeLLM())
    assert eng2.usage_today()["turns"] == 2


def test_check_blocked_limit_and_bedtime(tmp_path):
    cfg, _paths, eng = make_engine(tmp_path)
    assert eng.check_blocked() is None
    cfg.parental.daily_limit_min = 1
    eng.add_usage(seconds=60.0)
    assert eng.check_blocked() == "limit"
    # otklonimo limit i postavimo "tiho vreme" oko sada
    cfg.parental.daily_limit_min = 0
    now = datetime.now()
    start = (now - timedelta(minutes=2)).strftime("%H:%M")
    end = (now + timedelta(minutes=2)).strftime("%H:%M")
    cfg.parental.bedtime_start = start
    cfg.parental.bedtime_end = end
    cfg.parental.daily_limit_min = 0
    assert eng.check_blocked() == "bedtime"


def test_recent_questions_today_only(tmp_path):
    _cfg, _paths, eng = make_engine(tmp_path)
    eng.log_turn("Zdravo Remi", "Ćao!")
    recent = eng.recent_questions(10)
    assert len(recent) == 1
    assert recent[0]["user"] == "Zdravo Remi"
    assert recent[0]["assistant"] == "Ćao!"
    assert eng.recent_questions(10)[0]["ts"]


def test_stt_available_flag(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    cfg = Config()
    eng = RemiEngine(cfg, paths, FakeLLM())
    assert isinstance(eng.stt.available(), bool)


@pytest.mark.skipif(not (VOICE_DIR / "sr_RS-serbski_institut-medium.onnx").is_file(),
                    reason="srpski Piper glas nije dostupan na masini")
def test_piper_real_synthesis(tmp_path):
    cfg, paths, eng = make_engine(tmp_path, tts_engine="piper")
    cfg.robot.language = "sr"
    cfg.stt.language = "sr"
    cfg.tts.voice = "sr_RS-serbski_institut-medium"
    for name in ("sr_RS-serbski_institut-medium.onnx", "sr_RS-serbski_institut-medium.onnx.json"):
        try:
            os.symlink(VOICE_DIR / name, paths.piper_dir / name)
        except OSError:
            shutil.copy2(VOICE_DIR / name, paths.piper_dir / name)
    assert eng.tts.info()["piper"] is True
    pcm = eng.tts.synth("Zdravo! Ja sam Remi.")
    assert isinstance(pcm, bytes) and len(pcm) > 4000
    assert len(pcm) % 2 == 0
    # drugi poziv ide iz kesa (Piper je stohasticki, pa poredimo kes sa kesom)
    pcm_cached = eng.tts.cached("Zdravo! Ja sam Remi.")
    assert pcm_cached
    assert eng.tts.cached("Zdravo! Ja sam Remi.") == pcm_cached
    assert eng.tts.info()["cache"] >= 1


@pytest.mark.asyncio
async def test_process_text_answers_without_stt(tmp_path, monkeypatch):
    cfg, _paths, eng = make_engine(tmp_path)
    sent: list[dict] = []

    class WS:
        async def send_json(self, data):
            sent.append(data)

    async def fake_stream(ws, text, history):
        history.append({"role": "user", "content": text})
        history.append({"role": "assistant", "content": "Zdravo!"})
        await ws.send_json({"cmd": "say", "text": "Zdravo!", "emote": "neutral", "speaking_ms": 900})
        return "Zdravo!", 0, None

    async def fake_ack(ws):
        sent.append({"cmd": "ack"})

    async def fail_stt(*a, **k):
        raise AssertionError("STT ne treba da se poziva za tekst")

    monkeypatch.setattr(eng, "run_streaming_answer", fake_stream)
    monkeypatch.setattr(eng, "send_ack", fake_ack)
    monkeypatch.setattr(eng, "memory_update", lambda q, a: None)
    monkeypatch.setattr(eng.stt, "transcribe", fail_stt)
    history: list[dict] = []
    await eng.process_text(WS(), "  Zdravo  ", history)
    assert sent[0] == {"cmd": "state", "state": "thinking"}
    assert {"cmd": "ack"} in sent
    assert any(m.get("cmd") == "say" and m.get("text") == "Zdravo!" for m in sent)
    assert history[-1] == {"role": "assistant", "content": "Zdravo!"}
    assert eng.usage_today()["turns"] == 1 and eng.usage_today()["wakes"] == 1

    # prazan tekst -> samo idle, bez LLM-a
    sent.clear()

    async def fail_stream(*a, **k):
        raise AssertionError("LLM ne treba da se zove za prazan tekst")

    monkeypatch.setattr(eng, "run_streaming_answer", fail_stream)
    await eng.process_text(WS(), "   ", history)
    assert sent == [{"cmd": "state", "state": "thinking"}, {"cmd": "state", "state": "idle"}]


@pytest.mark.asyncio
async def test_process_text_respects_parental_block(tmp_path, monkeypatch):
    cfg, _paths, eng = make_engine(tmp_path)
    cfg.parental.daily_limit_min = 1
    eng.add_usage(seconds=120.0)
    sent: list[dict] = []

    class WS:
        async def send_json(self, data):
            sent.append(data)

    async def fake_send_say(ws, spoken, emote, pcm):
        sent.append({"cmd": "say", "text": spoken, "emote": emote, "speaking_ms": 100})

    monkeypatch.setattr(eng, "send_say", fake_send_say)
    monkeypatch.setattr(eng.tts, "cached", lambda text, key=None: b"")
    history: list[dict] = []
    await eng.process_text(WS(), "Zdravo", history)
    assert any(m.get("cmd") == "say" and m.get("emote") == "sleepy" for m in sent)
    assert history == []
