"""Zajednicki runtime Remi OS-a: putanje, config, LLM manager, downloader, engine."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from .config import Config, load_or_create
from .engine import RemiEngine
from .i18n import set_language
from .license import LicenseManager
from .llm.downloader import ModelDownloader
from .llm.manager import LLMManager
from .paths import AppPaths, default_paths, package_dir
from .robot_language import ROBOT_LANGUAGES, get_robot_language
from .voices import VoiceManager

DEFAULT_PERSONA_SRC = package_dir() / "persona" / "remi.md"


def ensure_default_files(paths: AppPaths) -> None:
    """Pripremi direktorijume i podrazumevane fajlove (persona, spakovani glas)."""
    import shutil

    from .paths import app_root

    paths.ensure()
    # Podrazumevane persone za sve jezike robota (sr: remi.md, en: remi.en.md, es: remi.es.md).
    # Postojeći fajlovi se ne prepisuju (korisnikove izmene ostaju).
    for lang in ROBOT_LANGUAGES:
        src = package_dir() / "persona" / str(get_robot_language(lang)["persona_filename"])
        if not src.exists():
            continue
        dst = paths.persona_file if lang == "sr" else paths.personas_dir / src.name
        if not dst.exists():
            try:
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            except OSError:
                pass
    # Ako je uz aplikaciju spakovan Piper glas (voices/piper), prekopiraj ga u podatke.
    bundled_voice = app_root() / "voices" / "piper"
    if bundled_voice.is_dir():
        for src in bundled_voice.iterdir():
            if not src.is_file():
                continue
            dst = paths.piper_dir / src.name
            if not dst.exists():
                try:
                    shutil.copy2(src, dst)
                except OSError:
                    pass


@dataclass
class Runtime:
    paths: AppPaths
    config: Config
    llm: LLMManager
    downloader: ModelDownloader
    engine: RemiEngine
    license: LicenseManager
    voices: VoiceManager
    _llm_thread: threading.Thread | None = field(default=None, repr=False)

    def update_config(self, patch: dict) -> Config:
        """Validiraj i primeni izmenu; mutira postojecu Config instancu (svi je dele)."""
        new = self.config.apply_update(patch)
        self.config.__dict__.update(new.__dict__)
        self.config.save(self.paths)
        return self.config

    def connected_robots(self) -> list[dict]:
        from . import ws_routes

        return ws_routes.connected_robots()

    def start_llm_async(self) -> None:
        """Pokreni LLM backend u pozadini (ne blokira UI/startup)."""
        if self.config.llm.backend != "builtin":
            return
        if self._llm_thread is not None and self._llm_thread.is_alive():
            return

        def _run() -> None:
            set_language(self.config.language)
            try:
                self.llm.start_backend(wait=True, timeout=180.0)
            except Exception:  # noqa: BLE001
                pass

        self._llm_thread = threading.Thread(target=_run, daemon=True, name="remi-llm-start")
        self._llm_thread.start()

    def shutdown(self) -> None:
        try:
            self.engine.shutdown()
        finally:
            self.llm.shutdown()


def build_runtime(paths: AppPaths | None = None) -> Runtime:
    paths = paths or default_paths()
    ensure_default_files(paths)
    config = load_or_create(paths)
    llm = LLMManager(config, paths)
    downloader = ModelDownloader(paths)
    engine = RemiEngine(config, paths, llm)
    license_mgr = LicenseManager(paths)
    voices = VoiceManager(paths)
    return Runtime(paths=paths, config=config, llm=llm, downloader=downloader, engine=engine,
                   license=license_mgr, voices=voices)
