"""Testovi za config.py (validacija, upis, izvedena polja)."""

from __future__ import annotations

import json

import pytest

from remi_os.config import Config, ConfigError, generate_token, load_or_create
from remi_os.paths import AppPaths


def test_defaults_and_token(tmp_path):
    paths = AppPaths(tmp_path)
    cfg = load_or_create(paths)
    assert paths.config_file.exists()
    assert cfg.server.port == 8770
    assert cfg.llm.backend == "builtin"
    assert cfg.tts.engine == "piper"
    assert len(cfg.server.token) >= 20
    # token se cuva i ucitava
    again = Config.load(paths)
    assert again.server.token == cfg.server.token


def test_roundtrip_preserves_values(tmp_path):
    paths = AppPaths(tmp_path)
    cfg = load_or_create(paths)
    cfg = cfg.apply_update({
        "llm": {"backend": "ollama", "model": "qwen3:4b", "temperature": 0.9, "gpu_layers": 12},
        "tts": {"engine": "espeak"},
        "parental": {"daily_limit_min": 45, "bedtime_start": "20:30", "bedtime_end": "07:15"},
        "robot": {"name": "Remi"},
    })
    cfg.save(paths)
    loaded = Config.load(paths)
    assert loaded.llm.backend == "ollama"
    assert loaded.llm.model == "qwen3:4b"
    assert loaded.llm.temperature == pytest.approx(0.9)
    assert loaded.llm.gpu_layers == 12
    assert loaded.tts.engine == "espeak"
    assert loaded.parental.daily_limit_min == 45
    assert loaded.parental.bedtime_start == "20:30"
    assert loaded.parental.bedtime_end == "07:15"


def test_apply_update_does_not_mutate_on_error():
    cfg = Config()
    original_backend = cfg.llm.backend
    with pytest.raises(ConfigError):
        cfg.apply_update({"llm": {"backend": "nepostojeci"}})
    assert cfg.llm.backend == original_backend


def test_apply_update_validations():
    cfg = Config()
    with pytest.raises(ConfigError):
        cfg.apply_update({"llm": {"temperature": 9}})
    with pytest.raises(ConfigError):
        cfg.apply_update({"llm": {"port": 99999}})
    with pytest.raises(ConfigError):
        cfg.apply_update({"parental": {"bedtime_start": "25:00"}})
    with pytest.raises(ConfigError):
        cfg.apply_update({"server": {"token": ""}})
    with pytest.raises(ConfigError):
        cfg.apply_update({"setup_complete": "da"})
    with pytest.raises(ConfigError):
        cfg.apply_update({"llm": "nije objekat"})


def test_unknown_keys_are_ignored():
    cfg = Config()
    new = cfg.apply_update({"llm": {"model": "x", "nepoznato": 1}, "nepoznata_sekcija": {}})
    assert new.llm.model == "x"
    assert not hasattr(new, "nepoznata_sekcija")


def test_gpu_layers_auto_is_none():
    cfg = Config()
    new = cfg.apply_update({"llm": {"gpu_layers": "auto"}})
    assert new.llm.gpu_layers is None
    new2 = cfg.apply_update({"llm": {"gpu_layers": None}})
    assert new2.llm.gpu_layers is None


def test_effective_llm_base_url_derivation():
    cfg = Config()
    cfg.llm.backend = "builtin"
    assert cfg.effective_llm_base_url() == "http://127.0.0.1:18080/v1"
    cfg.llm.backend = "ollama"
    assert cfg.effective_llm_base_url() == "http://127.0.0.1:11434/v1"
    cfg.llm.backend = "lmstudio"
    assert cfg.effective_llm_base_url() == "http://127.0.0.1:1234/v1"
    cfg.llm.backend = "remote"
    cfg.llm.base_url = "http://10.0.0.5:8000/v1/"
    assert cfg.effective_llm_base_url() == "http://10.0.0.5:8000/v1"
    cfg.llm.api_key = ""
    assert cfg.effective_llm_api_key() == "local"


def test_invalid_json_falls_back_to_defaults(tmp_path):
    paths = AppPaths(tmp_path)
    paths.ensure()
    paths.config_file.write_text("{ ovo nije json", encoding="utf-8")
    cfg = Config.load(paths)
    assert cfg.server.port == 8770


def test_invalid_field_in_file_falls_back(tmp_path):
    paths = AppPaths(tmp_path)
    paths.ensure()
    paths.config_file.write_text(json.dumps({
        "llm": {"backend": "???", "temperature": 0.7},
        "parental": {"daily_limit_min": 20},
    }), encoding="utf-8")
    cfg = Config.load(paths)
    assert cfg.llm.backend == "builtin"        # neispravno -> podrazumevano
    assert cfg.llm.temperature == 0.7          # ispravno polje ostaje
    assert cfg.parental.daily_limit_min == 20


def test_generate_token_unique():
    assert generate_token() != generate_token()


def test_robot_profile_default_and_update():
    cfg = Config()
    assert cfg.robot.profile == "remi-esp32"
    new = cfg.apply_update({"robot": {"profile": "openai-compatible"}})
    assert new.robot.profile == "openai-compatible"
    # konfiguracija bez polja profile (stari fajl) dobija podrazumevani profil
    old = Config.from_dict({"robot": {"name": "Remi"}})
    assert old.robot.profile == "remi-esp32"
