#!/usr/bin/env python3
"""Napravi factory (merged) firmware bin za one-click flešovanje iz browsera.

Koraci:
  1) pio run -e remi185_factory
  2) esptool merge-bin: bootloader@0x0 + partitions@0x8000 + boot_app0@0xe000 + app@0x10000
  3) upiše site/flash/remi185-factory.bin (pored site/flash/manifest.json)

Pokretanje (iz bilo kog direktorijuma):
    python firmware/scripts/build_factory.py
    python firmware/scripts/build_factory.py --skip-build
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FW_DIR = HERE.parent
REPO = FW_DIR.parent
OUT = REPO / "site" / "flash" / "remi185-factory.bin"

ENV = "remi185_factory"
OFFSETS = {
    "bootloader": 0x0,
    "partitions": 0x8000,
    "boot_app0": 0xE000,
    "firmware": 0x10000,
}
FLASH_ARGS = ["--flash_mode", "dio", "--flash_freq", "80m", "--flash_size", "16MB"]


def pio_core_dir() -> Path:
    env = os.environ.get("PLATFORMIO_CORE_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".platformio"


def find_pio() -> str:
    p = shutil.which("pio") or shutil.which("platformio")
    if not p:
        raise SystemExit("Ne nalazim 'pio'. Instaliraj PlatformIO ili dodaj u PATH.")
    return p


def find_esptool() -> tuple[Path, str]:
    """Vrati (esptool.py, python interpreter) iz PlatformIO paketa."""
    core = pio_core_dir()
    esptool_py = None
    for cand in (core / "packages" / "tool-esptoolpy" / "esptool.py",
                 core / "packages" / "tool-esptoolpy" / "esptool" / "__main__.py"):
        if cand.is_file():
            esptool_py = cand
            break
    if esptool_py is None:
        raise SystemExit(f"Ne nalazim esptool u {core / 'packages' / 'tool-esptoolpy'}")
    interpreters = []
    # pio skripta ima shebang ka svom python-u (uv tool / venv) - najpouzdanije
    pio = Path(find_pio())
    try:
        first = pio.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
        if first.startswith("#!"):
            parts = first[2:].strip().split()
            if parts:
                interpreters.append(Path(parts[0]))
    except (OSError, IndexError):
        pass
    resolved = pio.resolve()
    if resolved.parent.name in ("bin", "Scripts"):
        interpreters.append(resolved.parent / ("python.exe" if sys.platform == "win32" else "python"))
        interpreters.append(resolved.parent / "python3")
    interpreters += [Path(sys.executable), Path("python3"), Path("python")]
    for interp in interpreters:
        if not interp or not interp.is_file() and shutil.which(str(interp)) is None:
            continue
        probe = subprocess.run([str(interp), str(esptool_py), "--help"],
                               capture_output=True, text=True, timeout=60)
        if probe.returncode == 0:
            return esptool_py, str(interp)
    raise SystemExit("Greska: esptool ne moze da se pokrene ni sa jednim python-om "
                     "(PlatformIO esptool trazi 'rich_click' - pokreni kroz PlatformIO python).")


def find_boot_app0() -> Path:
    core = pio_core_dir()
    for p in sorted(core.glob("packages/framework-*/tools/partitions/boot_app0.bin")):
        return p
    raise SystemExit("Ne nalazim boot_app0.bin u PlatformIO paketima.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-build", action="store_true", help="ne pokreci pio run, koristi postojeci build")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    if not args.skip_build:
        print(f"[1/2] pio run -e {ENV} ...")
        rc = subprocess.call([find_pio(), "run", "-e", ENV], cwd=str(FW_DIR))
        if rc != 0:
            return rc
    else:
        print("[1/2] preskocen build")

    build = FW_DIR / ".pio" / "build" / ENV
    files = {
        "bootloader": build / "bootloader.bin",
        "partitions": build / "partitions.bin",
        "boot_app0": find_boot_app0(),
        "firmware": build / "firmware.bin",
    }
    for name, path in files.items():
        if not path.is_file():
            print(f"Nedostaje {name}: {path}", file=sys.stderr)
            print("Pokreni bez --skip-build ili prvo 'pio run -e remi185_factory'.", file=sys.stderr)
            return 2
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    esptool_py, interp = find_esptool()
    cmd = [interp, str(esptool_py), "--chip", "esp32s3", "merge-bin", "-o", str(out), *FLASH_ARGS,
           hex(OFFSETS["bootloader"]), str(files["bootloader"]),
           hex(OFFSETS["partitions"]), str(files["partitions"]),
           hex(OFFSETS["boot_app0"]), str(files["boot_app0"]),
           hex(OFFSETS["firmware"]), str(files["firmware"])]
    print("[2/2] merge:", " ".join(cmd[:6]), "...")
    rc = subprocess.call(cmd, cwd=str(FW_DIR))
    if rc != 0:
        return rc
    data = out.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    print(f"OK: {out} ({len(data)} bajtova, sha256 {sha})")
    print("Sledece: objavi site/flash/ (manifest.json + bin) na HTTPS i otvori u Chrome/Edge.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
