# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec za Remi OS (Windows, onedir, windowed).
# Build: pyinstaller --noconfirm --clean installer/windows/remios.spec --distpath dist --workpath build/pyi
# (iz remi-os/ direktorijuma; build.ps1 to radi umesto tebe)

import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

SPEC_DIR = Path(SPECPATH).resolve()
REMI_OS_DIR = SPEC_DIR.parent.parent
PKG_DIR = REMI_OS_DIR / "remi_os"

datas = [
    (str(PKG_DIR / "wizard" / "static"), "remi_os/wizard/static"),
    (str(PKG_DIR / "persona"), "remi_os/persona"),
]
binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "websockets",
    "websockets.legacy",
    "websockets.legacy.server",
    "qrcode.image.svg",
    "encodings.idna",
    "python_multipart",
    "python_multipart.multipart",
    "python_multipart.exceptions",
]

# Optionalni paketi: ako su instalirani u build venv-u, spakuj ih (STT/TTS).
for _pkg in (
    "remi_os",
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "piper_tts",
    "piper",
    "piper_phonemize",
    "av",
    "tokenizers",
    "huggingface_hub",
):
    try:
        _d, _b, _h = collect_all(_pkg)
        datas += _d
        binaries += _b
        hiddenimports += _h
    except Exception as _exc:  # noqa: BLE001
        print(f"[remios.spec] preskacem {_pkg}: {_exc}")

a = Analysis(
    [str(SPEC_DIR / "entry.py")],
    pathex=[str(REMI_OS_DIR)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "torch",
        "torchaudio",
        "torchvision",
        "scipy",
        "matplotlib",
        "pandas",
        "IPython",
        "pytest",
        "tkinter",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RemiOS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=None,  # dodaj npr. str(SPEC_DIR / "remi.ico") kada ikona postoji
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="RemiOS",
)
