"""Testovi za Linux portable build skripte (installer/linux/*.sh)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "installer" / "linux" / "build.sh"
SERVICE = ROOT / "installer" / "linux" / "install-service.sh"
BASH = shutil.which("bash")

pytestmark = pytest.mark.skipif(BASH is None, reason="bash nije dostupan")


def _run(args, env=None):
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    return subprocess.run(
        [BASH, *args], capture_output=True, text=True, timeout=30, env=full_env,
    )


def test_scripts_exist_and_syntax():
    assert BUILD.is_file() and SERVICE.is_file()
    for script in (BUILD, SERVICE):
        r = subprocess.run([BASH, "-n", str(script)], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr


def test_build_help_and_unknown_arg():
    r = _run([str(BUILD), "--help"])
    assert r.returncode == 0
    for flag in ("--skip-venv", "--skip-fetch", "--venv"):
        assert flag in r.stdout
    r = _run([str(BUILD), "--nepoznato"])
    assert r.returncode == 2
    assert "Nepoznat argument" in r.stderr


def test_build_rejects_unsupported_arch():
    r = _run([str(BUILD)], env={"REMI_OS_ARCH": "riscv64"})
    assert r.returncode == 1
    assert "Nepodrzana arhitektura" in r.stderr and "riscv64" in r.stderr


def test_build_venv_missing_error(tmp_path):
    r = _run(
        [str(BUILD), "--skip-venv", "--venv", str(tmp_path / "nema-venv")],
        env={"REMI_OS_ARCH": "x86_64"},
    )
    assert r.returncode == 1
    assert "Nema Pythona u venv-u" in r.stderr


def test_install_service_writes_unit_and_calls_systemctl(tmp_path):
    appdir = tmp_path / "RemiOS"
    appdir.mkdir()
    exe = appdir / "RemiOS"
    exe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    exe.chmod(0o755)
    shutil.copy2(SERVICE, appdir / "install-service.sh")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "systemctl.log"
    sc = bin_dir / "systemctl"
    sc.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit 0\n', encoding="utf-8")
    sc.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    r = subprocess.run(
        [BASH, str(appdir / "install-service.sh")],
        capture_output=True, text=True, timeout=30, env=env,
    )
    assert r.returncode == 0, r.stderr
    unit = home / ".config" / "systemd" / "user" / "remi-os.service"
    text = unit.read_text(encoding="utf-8")
    assert f"ExecStart={appdir}/RemiOS serve --host 0.0.0.0 --no-browser" in text
    assert "Environment=REMI_OS_HOME=" in text
    calls = log.read_text(encoding="utf-8")
    assert "daemon-reload" in calls
    assert "enable remi-os.service" in calls
    assert "restart remi-os.service" in calls


def test_install_service_missing_binary(tmp_path):
    shutil.copy2(SERVICE, tmp_path / "install-service.sh")
    r = _run([str(tmp_path / "install-service.sh")])
    assert r.returncode == 1
    assert "Nema izvrsnog fajla" in r.stderr
