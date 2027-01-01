"""Putanje podataka Remi OS-a (Windows/Linux/macOS).

Sve sto Remi OS cuva (konfiguracija, memorija, modeli, glasovi, logovi) zivi u
jednom direktorijumu podataka:

- Windows: %LOCALAPPDATA%\\RemiOS
- Linux:   $XDG_DATA_HOME/remi-os (ili ~/.local/share/remi-os)
- macOS:   ~/Library/Application Support/RemiOS

Za razvoj i testove moze se preko promenljive okruzenja REMI_OS_HOME
preusmeriti na proizvoljan direktorijum.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "RemiOS"
APP_SLUG = "remi-os"


def data_root() -> Path:
    """Korenski direktorijum podataka (postuje REMI_OS_HOME)."""
    env = os.environ.get("REMI_OS_HOME", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_SLUG


def app_root() -> Path:
    """Direktorijum instalacije aplikacije (frozen: pored exe-a; dev: remi-os/)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundled_bin_dir() -> Path:
    """Gde tražimo spakovane binarne alate (llama-server, ffmpeg, ...)."""
    env = os.environ.get("REMI_OS_BIN_DIR", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return app_root() / "bin"


def package_dir() -> Path:
    """Direktorijum instaliranog Python paketa (sadrzi wizard/static, persona)."""
    return Path(__file__).resolve().parent


@dataclass(frozen=True)
class AppPaths:
    """Sve putanje jednog Remi OS instalacionog prostora."""

    root: Path

    # --- osnovno ---
    @property
    def config_file(self) -> Path:
        return self.root / "config.json"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def memory_file(self) -> Path:
        # Legacy (migrira se u profiles.json pri prvom ucitavanju profila).
        return self.data_dir / "memory.json"

    @property
    def profiles_file(self) -> Path:
        return self.data_dir / "profiles.json"

    @property
    def parental_file(self) -> Path:
        return self.data_dir / "parental.json"

    @property
    def usage_file(self) -> Path:
        return self.data_dir / "usage.json"

    @property
    def license_file(self) -> Path:
        return self.data_dir / "license.json"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def conversations_log(self) -> Path:
        return self.logs_dir / "conversations.jsonl"

    @property
    def app_log(self) -> Path:
        return self.logs_dir / "remi-os.log"

    @property
    def llama_log(self) -> Path:
        return self.logs_dir / "llama-server.log"

    # --- sadrzaj ---
    @property
    def personas_dir(self) -> Path:
        return self.root / "persona"

    @property
    def persona_file(self) -> Path:
        return self.personas_dir / "remi.md"

    @property
    def models_dir(self) -> Path:
        return self.root / "models"

    @property
    def voices_dir(self) -> Path:
        return self.root / "voices"

    @property
    def piper_dir(self) -> Path:
        return self.voices_dir / "piper"

    @property
    def styletts_dir(self) -> Path:
        return self.voices_dir / "styletts"

    @property
    def cache_dir(self) -> Path:
        return self.root / "cache"

    @property
    def whisper_dir(self) -> Path:
        return self.cache_dir / "whisper"

    @property
    def tts_cache_dir(self) -> Path:
        return self.cache_dir / "tts"

    def ensure(self) -> "AppPaths":
        """Napravi sve direktorijume (idempotentno)."""
        for d in (self.root, self.data_dir, self.logs_dir, self.personas_dir,
                  self.models_dir, self.voices_dir, self.piper_dir, self.styletts_dir,
                  self.cache_dir, self.whisper_dir, self.tts_cache_dir):
            d.mkdir(parents=True, exist_ok=True)
        return self


def default_paths() -> AppPaths:
    return AppPaths(data_root())
