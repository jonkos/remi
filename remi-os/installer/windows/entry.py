"""Ulazna tacka za RemiOS.exe (PyInstaller, windowed) - pokrece `remi_os serve`."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def _write_crash(text: str) -> str:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    logs = Path(base) / "RemiOS" / "logs"
    try:
        logs.mkdir(parents=True, exist_ok=True)
        path = logs / "crash.log"
        path.write_text(text, encoding="utf-8", errors="replace")
        return str(path)
    except OSError:
        return str(logs / "crash.log")


def main() -> int:
    # U windowed exe-u (Windows) stdout/stderr znaju biti None; print tada ne radi.
    # Log fajl preuzima _setup_log_file u serve; ovde samo obezbedi da nisu None.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = sys.stdout
    try:
        from remi_os.cli import main as cli_main

        # Dvoklik = serve; RemiOS.exe doctor/selftest/version rade kao u CLI-ju.
        args = sys.argv[1:] or ["serve"]
        return int(cli_main(args) or 0)
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - prikazi korisniku i upisi log
        tb = traceback.format_exc()
        where = _write_crash(tb)
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"Remi OS nije mogao da se pokrene.\nDetalji su u:\n{where}",
                    "Remi OS",
                    0x10,
                )
            except Exception:  # noqa: BLE001
                pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
