"""Testovi za installer/linux-rpi/install.sh (bez pravog instaliranja)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "installer" / "linux-rpi" / "install.sh"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="bash nije dostupan")


def _run(args, env=None):
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    return subprocess.run(
        [BASH, str(SCRIPT), *args], capture_output=True, text=True, timeout=30, env=full_env,
    )


def test_script_syntax():
    r = subprocess.run([BASH, "-n", str(SCRIPT)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_help_and_unknown_arg():
    r = _run(["--help"])
    assert r.returncode == 0
    assert "--no-systemd" in r.stdout
    r = _run(["--nepoznato"])
    assert r.returncode == 2
    assert "Nepoznat argument" in r.stderr


def test_rejects_32bit_arm(tmp_path):
    r = _run(["--no-systemd"], {
        "REMI_OS_ARCH": "armv7l",
        "REMI_OS_DATA": str(tmp_path / "data"),
    })
    assert r.returncode == 1
    assert "64-bit" in r.stderr and "armv7l" in r.stderr
    assert not (tmp_path / "data").exists()


def test_missing_python(tmp_path):
    r = _run(["--no-systemd"], {
        "REMI_OS_ARCH": "aarch64",
        "REMI_OS_DATA": str(tmp_path / "data"),
        "REMI_OS_PYTHON": str(tmp_path / "nema-pythona"),
    })
    assert r.returncode == 1
    assert "python3" in r.stderr


def test_old_python_rejected(tmp_path):
    fake = tmp_path / "fake-python"
    fake.write_text(
        '#!/bin/sh\nif [ "$1" = "-c" ]; then exit 1; fi\necho "Python 3.9.2"\nexit 0\n'
    )
    fake.chmod(0o755)
    r = _run(["--no-systemd"], {
        "REMI_OS_ARCH": "aarch64",
        "REMI_OS_DATA": str(tmp_path / "data"),
        "REMI_OS_PYTHON": str(fake),
    })
    assert r.returncode == 1
    assert "3.11" in r.stderr and "3.9.2" in r.stderr
    assert not (tmp_path / "data" / "venv").exists()
