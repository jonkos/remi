"""Konfiguracija Remi OS-a (config.json) sa validacijom i atomskim upisom."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from .i18n import tr
from .paths import AppPaths
from .robot_language import (
    DEFAULT_ROBOT_LANGUAGE,
    ROBOT_LANGUAGES,
    infer_robot_language,
    normalize_robot_language,
    voice_for_language,
)

CONFIG_VERSION = 1
LLM_BACKENDS = ("builtin", "ollama", "lmstudio", "remote")
TTS_ENGINES = ("piper", "styletts", "espeak", "none")


def generate_token() -> str:
    """Nasumičan token za par robota/server (dovoljno dug za LAN)."""
    return secrets.token_urlsafe(24)


@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8770
    token: str = field(default_factory=generate_token)


@dataclass
class LLMConfig:
    backend: str = "builtin"          # builtin | ollama | lmstudio | remote
    base_url: str = ""                # prazno = izvedi iz backenda
    api_key: str = "local"
    model: str = ""                   # catalog id (builtin) ili naziv modela (ollama/lmstudio/remote)
    reasoning_effort: str = "none"
    temperature: float = 0.6
    max_tokens: int = 400
    context_size: int = 4096
    gpu_layers: int | None = None     # None = auto (svi slojevi na GPU ako je moguce)
    port: int = 18080                 # port ugradjenog llama-server-a


@dataclass
class STTConfig:
    model: str = "small"              # tiny/base/small/medium/large-v3
    language: str = "en"              # srpski/engleski/španski (prati robot.language)
    device: str = "auto"
    compute_type: str = "int8"


@dataclass
class TTSConfig:
    engine: str = "piper"             # piper | styletts | espeak | none
    voice: str = "en_US-amy-medium"   # podrazumevano prati robot.language
    rate: str = "+0%"


@dataclass
class RobotConfig:
    name: str = "Remi"
    profile: str = "remi-esp32"       # id iz remi_os.robots.ROBOT_PROFILES
    language: str = "en"              # sr | en | es - jezik robota (persona, glas, STT, wake)


@dataclass
class ParentalConfig:
    daily_limit_min: int = 30
    bedtime_start: str = "21:00"
    bedtime_end: str = "07:00"


@dataclass
class ConsentConfig:
    parent_ack: bool = False


_NESTED_TYPES: dict[str, type] = {
    "server": ServerConfig,
    "llm": LLMConfig,
    "stt": STTConfig,
    "tts": TTSConfig,
    "robot": RobotConfig,
    "parental": ParentalConfig,
    "consent": ConsentConfig,
}

_SCALAR_FIELDS = ("version", "setup_complete", "language")
# Polja koja se nikada ne smeju prihvatiti kroz nevalidan tip/opseg
_INT_RANGES: dict[tuple[str, str], tuple[int, int]] = {
    ("server", "port"): (1, 65535),
    ("llm", "port"): (1, 65535),
    ("llm", "max_tokens"): (16, 32768),
    ("llm", "context_size"): (256, 262144),
    ("parental", "daily_limit_min"): (0, 24 * 60),
    ("llm", "gpu_layers"): (0, 1000),
}
_FLOAT_RANGES: dict[tuple[str, str], tuple[float, float]] = {
    ("llm", "temperature"): (0.0, 2.0),
}


class ConfigError(ValueError):
    """Neispravna vrednost u konfiguraciji."""


def _check_hhmm(value: Any, name: str) -> str:
    s = str(value or "").strip()
    if s == "":
        return ""
    parts = s.split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ConfigError(tr(f"{name} mora biti HH:MM (ili prazno)", f"{name} must be HH:MM (or empty)"))
    h, m = int(parts[0]), int(parts[1])
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ConfigError(tr(f"{name} mora biti HH:MM", f"{name} must be HH:MM"))
    return f"{h:02d}:{m:02d}"


def _coerce_value(section: str, name: str, value: Any, default: Any) -> Any:
    """Konvertuj/validiraj jednu vrednost na osnovu podrazumevane vrednosti."""
    key = (section, name)
    if name == "token" and section == "server":
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(tr("server.token ne sme biti prazan", "server.token must not be empty"))
        return value.strip()
    if name == "gpu_layers" and section == "llm":
        if value is None or value == "" or (isinstance(value, str) and value.lower() == "auto"):
            return None
        if isinstance(value, bool):
            raise ConfigError(tr("llm.gpu_layers mora biti broj ili null", "llm.gpu_layers must be a number or null"))
        try:
            iv = int(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(tr("llm.gpu_layers mora biti broj ili null", "llm.gpu_layers must be a number or null")) from exc
        lo, hi = _INT_RANGES[key]
        if not lo <= iv <= hi:
            raise ConfigError(tr(f"llm.gpu_layers mora biti u opsegu {lo}..{hi}", f"llm.gpu_layers must be in range {lo}..{hi}"))
        return iv
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str) and value.strip().lower() in ("true", "false", "1", "0", "da", "ne"):
            return value.strip().lower() in ("true", "1", "da")
        raise ConfigError(tr(f"{section}.{name} mora biti true/false", f"{section}.{name} must be true/false"))
    if isinstance(default, int):
        if isinstance(value, bool):
            raise ConfigError(tr(f"{section}.{name} mora biti broj", f"{section}.{name} must be a number"))
        try:
            iv = int(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(tr(f"{section}.{name} mora biti broj", f"{section}.{name} must be a number")) from exc
        if key in _INT_RANGES:
            lo, hi = _INT_RANGES[key]
            if not lo <= iv <= hi:
                raise ConfigError(tr(f"{section}.{name} mora biti u opsegu {lo}..{hi}", f"{section}.{name} must be in range {lo}..{hi}"))
        return iv
    if isinstance(default, float):
        if isinstance(value, bool):
            raise ConfigError(tr(f"{section}.{name} mora biti broj", f"{section}.{name} must be a number"))
        try:
            fv = float(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(tr(f"{section}.{name} mora biti broj", f"{section}.{name} must be a number")) from exc
        if key in _FLOAT_RANGES:
            lo, hi = _FLOAT_RANGES[key]
            if not lo <= fv <= hi:
                raise ConfigError(tr(f"{section}.{name} mora biti u opsegu {lo}..{hi}", f"{section}.{name} must be in range {lo}..{hi}"))
        return fv
    # string
    if value is None:
        raise ConfigError(tr(f"{section}.{name} ne sme biti null", f"{section}.{name} must not be null"))
    sv = str(value)
    if key == ("robot", "language"):
        lang = normalize_robot_language(sv, default="")
        if not lang:
            raise ConfigError(tr(
                f"robot.language mora biti jedan od: {', '.join(ROBOT_LANGUAGES)}",
                f"robot.language must be one of: {', '.join(ROBOT_LANGUAGES)}",
            ))
        return lang
    if key == ("llm", "backend") and sv not in LLM_BACKENDS:
        raise ConfigError(tr(f"llm.backend mora biti jedan od: {', '.join(LLM_BACKENDS)}", f"llm.backend must be one of: {', '.join(LLM_BACKENDS)}"))
    if key == ("tts", "engine") and sv not in TTS_ENGINES:
        raise ConfigError(tr(f"tts.engine mora biti jedan od: {', '.join(TTS_ENGINES)}", f"tts.engine must be one of: {', '.join(TTS_ENGINES)}"))
    if section == "parental" and name in ("bedtime_start", "bedtime_end"):
        return _check_hhmm(sv, f"parental.{name}")
    return sv


@dataclass
class Config:
    version: int = CONFIG_VERSION
    setup_complete: bool = False
    language: str = "en"
    server: ServerConfig = field(default_factory=ServerConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    robot: RobotConfig = field(default_factory=RobotConfig)
    parental: ParentalConfig = field(default_factory=ParentalConfig)
    consent: ConsentConfig = field(default_factory=ConsentConfig)

    # ------------------------------------------------------------ serijalizacija
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "Config":
        if not isinstance(data, dict):
            return cls()
        kwargs: dict[str, Any] = {}
        for section, typ in _NESTED_TYPES.items():
            sub = data.get(section)
            if not isinstance(sub, dict):
                continue
            defaults = typ()
            allowed = {f.name: getattr(defaults, f.name) for f in fields(typ)}
            vals: dict[str, Any] = {}
            for name, default in allowed.items():
                if name not in sub:
                    continue
                try:
                    vals[name] = _coerce_value(section, name, sub[name], default)
                except ConfigError:
                    # Neispravna vrednost u fajlu -> zadrzi podrazumevanu (bez rusevanja starta).
                    continue
            kwargs[section] = typ(**vals)
        cfg = cls(**kwargs)
        raw_robot = data.get("robot")
        if not isinstance(raw_robot, dict) or "language" not in raw_robot:
            # Stariji config nema robot.language: sacuvaj dotadasnji jezik robota
            # (npr. srpski ako je stt.language/tts.voice bio srpski).
            cfg.robot.language = infer_robot_language(data)
        else:
            cfg.robot.language = normalize_robot_language(cfg.robot.language)
        if "setup_complete" in data and isinstance(data["setup_complete"], bool):
            cfg.setup_complete = data["setup_complete"]
        if "language" in data and isinstance(data["language"], str) and data["language"].strip():
            cfg.language = data["language"].strip()
        cfg.version = CONFIG_VERSION
        return cfg

    def apply_update(self, patch: dict[str, Any]) -> "Config":
        """Primeni delimičnu izmenu (validira; nepoznata polja ignoriši)."""
        if not isinstance(patch, dict):
            raise ConfigError(tr("patch mora biti objekat", "patch must be an object"))
        # prvo validiraj sve u kopiju, pa zameni (atomarnost izmene)
        new = self.copy()
        for key, value in patch.items():
            if key in ("setup_complete", "language"):
                if key == "setup_complete":
                    if not isinstance(value, bool):
                        raise ConfigError(tr("setup_complete mora biti true/false", "setup_complete must be true/false"))
                    new.setup_complete = value
                else:
                    if not isinstance(value, str) or not value.strip():
                        raise ConfigError(tr("language ne sme biti prazan", "language must not be empty"))
                    new.language = value.strip()
                continue
            typ = _NESTED_TYPES.get(key)
            if typ is None:
                continue
            if not isinstance(value, dict):
                raise ConfigError(tr(f"{key} mora biti objekat", f"{key} must be an object"))
            section_obj = getattr(new, key)
            defaults = typ()
            allowed = {f.name: getattr(defaults, f.name) for f in fields(typ)}
            for name, val in value.items():
                if name not in allowed:
                    continue
                coerced = _coerce_value(key, name, val, allowed[name])
                setattr(section_obj, name, coerced)
        # Promena jezika robota sinhronizuje STT jezik i podrazumevani glas, osim
        # ako je isti patch eksplicitno zadao stt.language / tts.voice.
        robot_patch = patch.get("robot") if isinstance(patch.get("robot"), dict) else {}
        if "language" in robot_patch:
            lang = normalize_robot_language(new.robot.language)
            new.robot.language = lang
            stt_patch = patch.get("stt") if isinstance(patch.get("stt"), dict) else {}
            tts_patch = patch.get("tts") if isinstance(patch.get("tts"), dict) else {}
            if "language" not in stt_patch:
                new.stt.language = lang
            if "voice" not in tts_patch:
                new.tts.voice = voice_for_language(lang)
        return new

    def copy(self) -> "Config":
        return Config.from_dict(self.to_dict())

    # ------------------------------------------------------------ izvedena polja
    @property
    def token(self) -> str:
        return self.server.token

    def effective_llm_base_url(self) -> str:
        base = (self.llm.base_url or "").strip().rstrip("/")
        if base:
            return base
        if self.llm.backend == "builtin":
            return f"http://127.0.0.1:{self.llm.port}/v1"
        if self.llm.backend == "ollama":
            return "http://127.0.0.1:11434/v1"
        if self.llm.backend == "lmstudio":
            return "http://127.0.0.1:1234/v1"
        return ""

    def effective_llm_api_key(self) -> str:
        return (self.llm.api_key or "").strip() or "local"

    # ------------------------------------------------------------ fajl
    @classmethod
    def load(cls, paths: AppPaths) -> "Config":
        path = paths.config_file
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        return cls.from_dict(data)

    def save(self, paths: AppPaths) -> None:
        paths.ensure()
        path = paths.config_file
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        fd, tmp_name = tempfile.mkstemp(prefix="config.", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        # Na POSIX-u ograniči prava (token); na Windows-u ovo nije primenljivo.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def load_or_create(paths: AppPaths) -> Config:
    """Učitaj config; ako ne postoji, napravi podrazumevani i upiši ga."""
    cfg = Config.load(paths)
    if not paths.config_file.exists():
        cfg.save(paths)
    return cfg
