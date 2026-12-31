"""Komandna linija Remi OS-a: remi-os serve | doctor | version."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser

from . import __version__
from .app import create_app
from .hardware import detect_hardware
from .paths import default_paths

CREATION_FLAGS_NOTE = ""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="remi-os", description="Remi OS - lokalni mozak za decjeg robota")
    parser.add_argument("--version", action="store_true", help="prikazi verziju")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="pokreni Remi OS server (podrazumevano)")
    p_serve.add_argument("--host", default=None, help="adresa za slusanje (podrazumevano iz config-a)")
    p_serve.add_argument("--port", type=int, default=None, help="port (podrazumevano iz config-a)")
    p_serve.add_argument("--no-browser", action="store_true", help="ne otvaraj browser")

    sub.add_parser("doctor", help="dijagnostika: hardver, LLM backend, model, glas")
    sub.add_parser("selftest", help="provera paketa: UI fajlovi, opcioni moduli (STT/TTS), glas")
    p_lic = sub.add_parser("license", help="Pro licenca: status | activate <kljuc> | validate | deactivate")
    p_lic.add_argument("action", nargs="?", default="status",
                       choices=["status", "activate", "validate", "deactivate"])
    p_lic.add_argument("key", nargs="?", default="", help="Creem licencni kljuc (za activate)")
    p_lic.add_argument("--name", default="", help="naziv uredjaja (instance_name, opciono)")
    sub.add_parser("version", help="prikazi verziju")
    return parser


def _already_running(port: int) -> bool:
    """Da li na portu vec radi Remi OS (da dvoklik ne pravi drugu instancu)?"""
    try:
        import json
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return bool(data.get("ok")) and data.get("name") == "Remi OS"
    except Exception:  # noqa: BLE001
        return False


class _Tee:
    """Upisuje u vise stream-ova (konzola + log fajl); None stream-ovi se preskacu."""

    def __init__(self, *streams):
        self.streams = [s for s in streams if s is not None]

    def write(self, data):
        for s in self.streams:
            try:
                s.write(data)
            except Exception:  # noqa: BLE001
                pass
        return len(data)

    def flush(self):
        for s in self.streams:
            try:
                s.flush()
            except Exception:  # noqa: BLE001
                pass

    def isatty(self):
        return False


def _setup_log_file(runtime):
    """Preusmeri stdout/stderr i u logs/remi-os.log (bitno za windowed/frozen exe)."""
    try:
        runtime.paths.ensure()
        log_fh = open(runtime.paths.app_log, "a", encoding="utf-8", buffering=1)
    except OSError:
        return None
    orig_out = sys.__stdout__
    orig_err = sys.__stderr__
    sys.stdout = _Tee(orig_out, log_fh)
    sys.stderr = _Tee(orig_err, log_fh)
    return log_fh


def _cmd_serve(args) -> int:
    from .runtime import build_runtime

    runtime = build_runtime()
    if args.host:
        runtime.config.server.host = args.host
    if args.port:
        runtime.config.server.port = args.port
    host = runtime.config.server.host
    port = int(runtime.config.server.port)
    page = "/panel" if runtime.config.setup_complete else "/setup"
    url = f"http://127.0.0.1:{port}{page}"
    if _already_running(port):
        print(f"Remi OS vec radi: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    _setup_log_file(runtime)
    app = create_app(runtime)
    print(f"Remi OS {__version__}: {url}")
    print(f"Podaci: {runtime.paths.root}")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        import uvicorn
    except ImportError:
        print("Nedostaje uvicorn: pip install 'remi-os'", file=sys.stderr)
        return 1
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=False)
    return 0


def _cmd_doctor(args) -> int:
    from .runtime import build_runtime

    runtime = build_runtime()
    paths = runtime.paths
    cfg = runtime.config
    hw = detect_hardware()
    print(f"Remi OS {__version__}")
    print(f"Podaci: {paths.root}")
    print(f"Config: {paths.config_file} (setup_complete={cfg.setup_complete})")
    print(f"Hardver: {hw.os} {hw.arch}, CPU x{hw.cpu_count}, RAM {hw.ram_gb} GB, "
          f"GPU {hw.gpu_name or '-'} ({hw.vram_gb} GB, {hw.gpu_kind})")
    if cfg.llm.backend == "builtin":
        print(f"LLM: builtin, model={cfg.llm.model or '-'}, base={runtime.llm.effective_base_url()}")
        print(f"  llama-server: {runtime.llm.find_llama_server() or 'NIJE PRONADJEN'}")
        mp = runtime.llm.resolve_model_path()
        print(f"  model fajl: {mp} ({'OK' if mp and mp.is_file() else 'NEDOSTAJE'})")
    else:
        print(f"LLM: {cfg.llm.backend}, model={cfg.llm.model or '-'}, base={runtime.llm.effective_base_url()}")
    status = runtime.llm.status()
    print(f"  status: available={status['available']} detail={status['detail']}")
    try:
        print("  backends:", json.dumps(
            {k: v.available for k, v in runtime.llm.probe_backends().items()}, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print("  backends: greska", exc)
    try:
        print("TTS:", json.dumps(runtime.engine.tts.info(), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print("TTS: greska", exc)
    print(f"Token: {cfg.server.token[:6]}... ({len(cfg.server.token)} znakova)")
    print(f"WS: ws://<LAN-IP>:{cfg.server.port}/ws  |  OpenAI: http://<LAN-IP>:{cfg.server.port}/v1")
    runtime.shutdown()
    return 0


def _cmd_selftest(args) -> int:
    """Provera da li je paket ispravno spakovan (UI, persona, opcioni moduli, glas, alati)."""
    import importlib

    from .paths import app_root, bundled_bin_dir, default_paths, package_dir

    failures = 0
    paths = default_paths()
    log_fh = None
    orig_stdout = sys.stdout
    try:
        paths.ensure()
        log_fh = open(paths.logs_dir / "selftest.log", "w", encoding="utf-8")
        sys.stdout = _Tee(orig_stdout, log_fh)
    except OSError:
        log_fh = None
    try:
        return _selftest_body(paths, failures, app_root, bundled_bin_dir, package_dir, importlib)
    finally:
        sys.stdout = orig_stdout
        try:
            if log_fh is not None:
                log_fh.close()
        except OSError:
            pass


def _selftest_body(paths, failures: int, app_root, bundled_bin_dir, package_dir, importlib) -> int:
    print(f"Remi OS {__version__} selftest (frozen={getattr(sys, 'frozen', False)})")
    print(f"App: {app_root()}")
    print(f"Podaci: {paths.root}")
    print(f"Log: {paths.logs_dir / 'selftest.log'}")
    try:
        paths.ensure()
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] podaci nisu upisivi: {exc}")
        failures += 1
    # Ako je uz aplikaciju spakovan Piper glas (voices/piper), prekopiraj ga u podatke.
    try:
        import shutil

        bundled_voice = app_root() / "voices" / "piper"
        if bundled_voice.is_dir():
            for src in bundled_voice.iterdir():
                if src.is_file():
                    dst = paths.piper_dir / src.name
                    if not dst.exists():
                        shutil.copy2(src, dst)
    except OSError:
        pass

    static = package_dir() / "wizard" / "static"
    needed = ("index.html", "app.js", "panel.js", "style.css", "panel.html", "manifest.webmanifest",
              "sim.html", "sim.js")
    missing = [f for f in needed if not (static / f).is_file()]
    if missing:
        print(f"[FAIL] UI fajlovi — nedostaju: {missing}")
        failures += 1
    else:
        print("[OK] UI fajlovi")
    icon_pngs = list((static / "icons").glob("*.png")) if (static / "icons").is_dir() else []
    if icon_pngs:
        print(f"[OK] PWA ikone ({len(icon_pngs)})")
    else:
        print("[WARN] PWA ikone (static/icons/*.png) nisu spakovane")

    if paths.persona_file.exists() or (package_dir() / "persona" / "remi.md").is_file():
        print("[OK] persona")
    else:
        print("[FAIL] persona/remi.md")
        failures += 1

    for label, mod in (
        ("qrcode", "qrcode"),
        ("faster-whisper (STT)", "faster_whisper"),
        ("ctranslate2", "ctranslate2"),
        ("onnxruntime", "onnxruntime"),
        ("piper-tts (TTS)", "piper_tts"),
        ("zeroconf (mDNS)", "zeroconf"),
    ):
        try:
            importlib.import_module(mod)
            print(f"[OK] {label}")
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] {label}: {type(exc).__name__}: {str(exc)[:100]}")

    try:
        from .tts import find_ffmpeg

        ff = find_ffmpeg()
        print(("[OK] " if ff else "[WARN] ") + f"ffmpeg: {ff or 'nije nadjen'}")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] ffmpeg: {exc}")
    try:
        from .llm.manager import LLMManager
        from .config import load_or_create

        mgr = LLMManager(load_or_create(paths), paths)
        lb = mgr.find_llama_server()
        print(("[OK] " if lb else "[WARN] ") + f"llama-server: {lb or 'nije nadjen (bin/ pored exe-a)'}")
        print(f"  bin dir: {bundled_bin_dir()}")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] llama-server provera: {exc}")

    voice_dir = paths.piper_dir
    bundled_voice = app_root() / "voices" / "piper"
    voices = list(voice_dir.glob("*.onnx"))
    if voices:
        print(f"[OK] Piper glas: {voices[0].name}")
    elif bundled_voice.is_dir() and list(bundled_voice.glob("*.onnx")):
        print("[WARN] Piper glas je u paketu ali nije prekopiran u podatke (pokreni server jednom)")
    else:
        print("[WARN] Piper glas nije pronadjen (voices/piper)")

    try:
        from .config import load_or_create
        from .tts import TTS

        cfg = load_or_create(paths)
        tts = TTS(cfg, paths)
        ti = tts.info()
        if ti.get("piper") or ti.get("espeak"):
            pcm = tts.synth("Zdravo, ja sam Remi.")
            print(("[OK] " if pcm else "[WARN] ") + f"TTS proba: {len(pcm)} bajtova PCM (engine={cfg.tts.engine})")
            tts.shutdown()
        else:
            print("[WARN] TTS: ni piper ni espeak nisu dostupni")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] TTS proba: {exc}")

    print("Rezultat:", "OK" if failures == 0 else f"{failures} problema")
    return 0 if failures == 0 else 1


def _print_license_status(st: dict) -> None:
    print(("PRO: " if st.get("pro") else "CORE: ") + str(st.get("message") or ""))
    if st.get("key_masked"):
        print(f"  Kljuc: {st['key_masked']}  uredjaj: {st.get('instance_name') or '-'}")
    if st.get("last_checked"):
        print(f"  Poslednja provera: {st['last_checked']}")
    if st.get("valid_until"):
        print(f"  Vazi do: {st['valid_until']}")


def _cmd_license(args) -> int:
    from .license import LicenseError
    from .runtime import build_runtime

    rt = build_runtime()
    action = args.action or "status"
    try:
        if action == "status":
            _print_license_status(rt.license.status())
        elif action == "activate":
            if not args.key:
                print("Nedostaje kljuc: remi-os license activate <KEY>", file=sys.stderr)
                return 2
            _print_license_status(rt.license.activate(args.key, args.name or None))
        elif action == "validate":
            _print_license_status(rt.license.validate(True))
        elif action == "deactivate":
            _print_license_status(rt.license.deactivate())
    except LicenseError as exc:
        print(f"Greska: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.version or args.command == "version":
        print(__version__)
        return 0
    if args.command == "doctor":
        return _cmd_doctor(args)
    if args.command == "selftest":
        return _cmd_selftest(args)
    if args.command == "license":
        return _cmd_license(args)
    # podrazumevano: serve
    if args.command is None:
        return _cmd_serve(argparse.Namespace(host=None, port=None, no_browser=False))
    if args.command == "serve":
        return _cmd_serve(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
