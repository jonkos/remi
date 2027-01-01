"""Testovi za jezik robota (sr/en/es): config, wake, persona, fraze, glasovi i API."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app
from remi_os.config import Config, ConfigError
from remi_os.engine import RemiEngine, strip_wake
from remi_os.paths import AppPaths
from remi_os.robot_language import (
    ROBOT_LANGUAGES,
    get_robot_language,
    normalize_robot_language,
    voice_for_language,
)
from remi_os.runtime import build_runtime, ensure_default_files
from remi_os.voices import VOICES, VoiceError, VoiceManager

ROOT = Path(__file__).resolve().parents[1]


class FakeLLM:
    def effective_base_url(self) -> str:
        return "http://127.0.0.1:9/v1"

    def effective_api_key(self) -> str:
        return "local"


def make_engine(tmp_path, language="en"):
    paths = AppPaths(tmp_path / "RemiOS")
    paths.ensure()
    cfg = Config()
    cfg.tts.engine = "none"
    cfg.parental.bedtime_start = ""
    cfg.parental.bedtime_end = ""
    cfg.robot.language = language
    cfg.stt.language = language
    cfg.tts.voice = voice_for_language(language)
    eng = RemiEngine(cfg, paths, FakeLLM())
    return cfg, paths, eng


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def test_defaults_are_english_robot():
    cfg = Config()
    assert cfg.robot.language == "en"
    assert cfg.stt.language == "en"
    assert cfg.tts.voice == "en_US-amy-medium"


def test_old_config_without_robot_language_keeps_serbian():
    old = {
        "stt": {"language": "sr"},
        "tts": {"voice": "sr_RS-serbski_institut-medium"},
        "robot": {"name": "Remi", "profile": "remi-esp32"},
    }
    cfg = Config.from_dict(old)
    assert cfg.robot.language == "sr"
    assert cfg.stt.language == "sr"
    assert cfg.tts.voice == "sr_RS-serbski_institut-medium"


def test_old_config_infers_english_or_spanish_from_voice():
    assert Config.from_dict({"stt": {"language": "en"}}).robot.language == "en"
    assert Config.from_dict({"stt": {"language": "es"}}).robot.language == "es"
    assert Config.from_dict({"tts": {"voice": "es_ES-davefx-medium"}}).robot.language == "es"
    assert Config.from_dict({"stt": {"language": "de"}}).robot.language == "de"
    assert Config.from_dict({"tts": {"voice": "fr_FR-siwis-medium"}}).robot.language == "fr"


def test_apply_update_robot_language_syncs_stt_and_voice():
    cfg = Config()
    es = cfg.apply_update({"robot": {"language": "es"}})
    assert es.robot.language == "es"
    assert es.stt.language == "es"
    assert es.tts.voice == "es_ES-davefx-medium"
    sr = es.apply_update({"robot": {"language": "sr"}})
    assert sr.stt.language == "sr"
    assert sr.tts.voice == "sr_RS-serbski_institut-medium"
    # eksplicitni override u istom patch-u ima prednost
    custom = cfg.apply_update({"robot": {"language": "es"}, "stt": {"language": "auto"}})
    assert custom.stt.language == "auto"
    assert custom.tts.voice == "es_ES-davefx-medium"
    de = cfg.apply_update({"robot": {"language": "de"}})
    assert de.stt.language == "de" and de.tts.voice == "de_DE-thorsten-high"
    fr = cfg.apply_update({"robot": {"language": "fr"}})
    assert fr.stt.language == "fr" and fr.tts.voice == "fr_FR-siwis-medium"


def test_invalid_robot_language_rejected():
    cfg = Config()
    with pytest.raises(ConfigError):
        cfg.apply_update({"robot": {"language": "it"}})


def test_normalize_and_info():
    assert normalize_robot_language("EN") == "en"
    assert normalize_robot_language("es-ES") == "es"
    assert normalize_robot_language("sr-Latn") == "sr"
    assert normalize_robot_language("de-DE") == "de"
    assert normalize_robot_language("fr") == "fr"
    assert normalize_robot_language("nepoznato") == "en"
    assert set(ROBOT_LANGUAGES) == {"sr", "en", "es", "de", "fr"}
    assert get_robot_language("sr")["wake_word"] == "Hej Remi"
    assert get_robot_language("en")["wake_word"] == "Hey Remi"
    assert get_robot_language("es")["wake_word"] == "Hola Remi"
    assert get_robot_language("de")["wake_word"] == "Hallo Remi"
    assert get_robot_language("fr")["wake_word"] == "Salut Rémi"


# ---------------------------------------------------------------------------
# Wake reč
# ---------------------------------------------------------------------------
def test_strip_wake_english():
    assert strip_wake("Hey Remi, what's up?") == "what's up"
    assert strip_wake("Hey Remi") == ""
    assert strip_wake("Hello Remi, tell me a story") == "tell me a story"
    assert strip_wake("Ok Remi") == ""
    assert strip_wake("what's up") is None


def test_strip_wake_spanish():
    assert strip_wake("Hola Remi, ¿cómo estás?") == "cómo estás"
    assert strip_wake("¡Hola Remi!") == ""
    assert strip_wake("Oye Remi, cuéntame un cuento") == "cuéntame un cuento"
    assert strip_wake("¿cómo estás?") is None


def test_strip_wake_german_and_french():
    assert strip_wake("Hallo Remi, wie geht es dir?") == "wie geht es dir"
    assert strip_wake("Hallo Remi") == ""
    # Whisper cesto napise "Renmi"/"Remy" umesto "Remi"
    assert strip_wake("Hallo Renmi, wie geht es dir?") == "wie geht es dir"
    assert strip_wake("Hallo Remy") == ""
    assert strip_wake("wie geht es dir") is None
    assert strip_wake("Salut Remi, ça va ?") == "ça va"
    assert strip_wake("Salut Rémi !") == ""
    assert strip_wake("Bonjour Rémy, raconte une histoire") == "raconte une histoire"
    assert strip_wake("Coucou Remi") == ""
    assert strip_wake("ça va ?") is None


# ---------------------------------------------------------------------------
# Persona i memorija
# ---------------------------------------------------------------------------
def test_persona_files_for_all_languages(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    ensure_default_files(paths)
    names = sorted(p.name for p in paths.personas_dir.glob("remi*.md"))
    assert names == ["remi.de.md", "remi.en.md", "remi.es.md", "remi.fr.md", "remi.md"]
    assert "You are Remi" in (paths.personas_dir / "remi.en.md").read_text(encoding="utf-8")
    assert "Eres Remi" in (paths.personas_dir / "remi.es.md").read_text(encoding="utf-8")
    assert "Du bist Remi" in (paths.personas_dir / "remi.de.md").read_text(encoding="utf-8")
    assert "Tu es Rémi" in (paths.personas_dir / "remi.fr.md").read_text(encoding="utf-8")


def test_system_prompt_and_memory_follow_robot_language(tmp_path):
    for lang, word in (("en", "The child's name is Mila."), ("es", "El nombre del niño es Mila."),
                       ("de", "Das Kind heißt Mila."), ("fr", "L'enfant s'appelle Mila."),
                       ("sr", "Detetovo ime je Mila.")):
        _cfg, _paths, eng = make_engine(tmp_path / lang, language=lang)
        eng.save_memory({"child_name": "Mila", "interests": ["dinosauri"], "facts": ["ima mačku"]})
        sp = eng.system_prompt()
        assert word in sp
        assert "dinosauri" in sp and "ima mačku" in sp
        if lang == "en":
            assert "Local memory about the child" in sp
            assert "You are Remi" in sp
        elif lang == "es":
            assert "Memoria local sobre el niño" in sp
            assert "Eres Remi" in sp
        elif lang == "de":
            assert "Lokales Gedächtnis über das Kind" in sp
            assert "Du bist Remi" in sp
        elif lang == "fr":
            assert "Mémoire locale sur l'enfant" in sp
            assert "Tu es Rémi" in sp
        else:
            assert "Lokalna memorija o detetu" in sp


def test_package_personas_exist():
    pdir = ROOT / "remi_os" / "persona"
    assert (pdir / "remi.md").is_file()
    assert (pdir / "remi.en.md").is_file()
    assert (pdir / "remi.es.md").is_file()
    assert (pdir / "remi.de.md").is_file()
    assert (pdir / "remi.fr.md").is_file()


@pytest.mark.asyncio
async def test_parental_block_text_follows_robot_language(tmp_path, monkeypatch):
    for lang, phrase in (("en", "See you tomorrow"), ("es", "Hasta mañana"),
                         ("de", "Bis morgen"), ("fr", "À demain"), ("sr", "Vidimo se sutra")):
        cfg, _paths, eng = make_engine(tmp_path / lang, language=lang)
        cfg.parental.daily_limit_min = 1
        eng.add_usage(seconds=120.0)
        sent: list[dict] = []

        class WS:
            async def send_json(self, data):
                sent.append(data)

        async def fake_send_say(ws, spoken, emote, pcm):
            sent.append({"cmd": "say", "text": spoken, "emote": emote})

        monkeypatch.setattr(eng, "send_say", fake_send_say)
        monkeypatch.setattr(eng.tts, "cached", lambda text, key=None: b"")
        await eng.process_text(WS(), "Hello", [])
        says = [m for m in sent if m.get("cmd") == "say"]
        assert says and phrase in says[0]["text"]


# ---------------------------------------------------------------------------
# TTS: keš po jeziku
# ---------------------------------------------------------------------------
def test_tts_cache_is_language_scoped(tmp_path, monkeypatch):
    cfg, _paths, eng = make_engine(tmp_path, language="sr")
    calls: list[str] = []

    def fake_synth(text):
        calls.append(text)
        return b"pcm:" + cfg.robot.language.encode()

    monkeypatch.setattr(eng.tts, "synth", fake_synth)
    a = eng.tts.cached("Hello", "k")
    assert a == b"pcm:sr"
    cfg.robot.language = "en"
    b = eng.tts.cached("Hello", "k")
    assert b == b"pcm:en"
    assert len(calls) == 2
    # ponovni poziv na istom jeziku ide iz keša
    assert eng.tts.cached("Hello", "k") == b"pcm:en"
    assert len(calls) == 2


# ---------------------------------------------------------------------------
# Glasovi (katalog + download)
# ---------------------------------------------------------------------------
def test_voice_catalog_covers_all_robot_languages():
    by_lang = {}
    for voice_id, info in VOICES.items():
        by_lang[info["language"]] = voice_id
        files = info["files"]
        assert files and files[0]["filename"].endswith(".onnx")
        assert files[1]["filename"].endswith(".onnx.json")
        for f in files:
            assert f["url"].startswith("https://huggingface.co/")
            assert len(f["sha256"]) == 64 and f["size"] > 0
    assert set(by_lang) == set(ROBOT_LANGUAGES)
    for lang in ROBOT_LANGUAGES:
        assert voice_for_language(lang) == by_lang[lang]


def test_packaging_manifest_has_voice_assets_matching_catalog():
    manifest = json.loads((ROOT / "packaging" / "manifest.json").read_text(encoding="utf-8"))
    for plat, data in manifest["platforms"].items():
        assets = {a["name"]: a for a in data["assets"]}
        for lang, name in (("sr", "piper-voice-sr"), ("en", "piper-voice-en"),
                           ("es", "piper-voice-es"), ("de", "piper-voice-de"),
                           ("fr", "piper-voice-fr")):
            assert name in assets, f"{plat}: {name}"
            asset = assets[name]
            info = VOICES[voice_for_language(lang)]
            got = {f["filename"]: f for f in asset["files"]}
            for f in info["files"]:
                assert got[f["filename"]]["sha256"] == f["sha256"]
                assert got[f["filename"]]["size"] == f["size"]
                assert got[f["filename"]]["url"] == f["url"]


class _FileHandler(BaseHTTPRequestHandler):
    payloads: dict[str, bytes] = {}

    def log_message(self, *args):
        pass

    def do_GET(self):
        data = self.payloads.get(self.path)
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def test_voice_manager_downloads_and_reports_status(tmp_path, monkeypatch):
    files = {"/v.onnx": b"fake-onnx-data", "/v.onnx.json": b'{"x": 1}'}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FileHandler)
    _FileHandler.payloads = files
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setitem(VOICES, "test_voice", {
        "language": "en",
        "label": "Test",
        "files": [
            {"filename": "v.onnx", "url": base + "/v.onnx",
             "sha256": hashlib.sha256(files["/v.onnx"]).hexdigest(), "size": len(files["/v.onnx"])},
            {"filename": "v.onnx.json", "url": base + "/v.onnx.json",
             "sha256": hashlib.sha256(files["/v.onnx.json"]).hexdigest(), "size": len(files["/v.onnx.json"])},
        ],
    })
    try:
        paths = AppPaths(tmp_path / "RemiOS")
        paths.ensure()
        vm = VoiceManager(paths)
        assert vm.is_ready("test_voice") is False
        assert vm.start("test_voice") is True
        vm.wait(10)
        assert vm.is_ready("test_voice") is True
        st = vm.status("test_voice")
        assert st["ready"] is True and st["active"] is False and st["percent"] == 100.0
        assert (paths.piper_dir / "v.onnx").read_bytes() == files["/v.onnx"]
        # vec preuzet -> start vraca False
        assert vm.start("test_voice") is False
        with pytest.raises(VoiceError):
            vm.start("nema-ovog-glasa")
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# API: jezik robota + glas + test promptovi
# ---------------------------------------------------------------------------
@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.parental.bedtime_start = ""
    rt.config.parental.bedtime_end = ""
    rt.config.save(paths)
    return rt


def test_state_exposes_robot_language_voice(runtime):
    app = create_app(runtime)
    with TestClient(app) as client:
        s = client.get("/api/setup/state").json()
        assert s["robot_language"]["id"] == "en"
        assert s["wake_word"] == "Hey Remi"
        assert s["voice"]["voice"] == "en_US-amy-medium"
        ids = [x["id"] for x in s["robot_languages"]]
        assert ids == ["sr", "en", "es", "de", "fr"]
        assert {x["wake_word"] for x in s["robot_languages"]} == {
            "Hej Remi", "Hey Remi", "Hola Remi", "Hallo Remi", "Salut Rémi",
        }


def test_set_robot_language_via_api_and_prompts(runtime, monkeypatch):
    app = create_app(runtime)
    with TestClient(app) as client:
        r = client.post("/api/setup/config", json={"robot": {"language": "es"}})
        assert r.status_code == 200
        cfg = r.json()["config"]
        assert cfg["robot"]["language"] == "es"
        assert cfg["stt"]["language"] == "es"
        assert cfg["tts"]["voice"] == "es_ES-davefx-medium"
        assert runtime.config.robot.language == "es"

        # test-llm salje podrazumevani prompt na jeziku robota
        seen: list[str] = []
        monkeypatch.setattr(runtime.llm, "test_chat", lambda prompt=None, timeout=120.0: (
            seen.append(prompt) or {"ok": True, "reply": "ok", "error": ""}))
        r = client.post("/api/setup/test-llm", json={})
        assert r.status_code == 200
        assert seen and "Preséntate" in seen[-1]

        # test-tts podrazumevani tekst na jeziku robota
        seen_tts: list[str] = []
        monkeypatch.setattr(runtime.engine.tts, "synth", lambda text: (
            seen_tts.append(text) or b"\x00\x00" * 200))
        r = client.post("/api/setup/test-tts", json={})
        assert r.status_code == 200 and r.json()["ok"] is True
        assert seen_tts and "Soy Remi" in seen_tts[-1]

        # voice status prati izabrani jezik
        v = client.get("/api/setup/voice").json()
        assert v["language"] == "es"
        assert v["wake_word"] == "Hola Remi"
        assert v["voice"]["voice"] == "es_ES-davefx-medium"
        assert v["languages"][2]["id"] == "es"

        # prepare-voice za nepoznat jezik -> 400
        r = client.post("/api/setup/prepare-voice", json={"language": "it"})
        assert r.status_code == 400
