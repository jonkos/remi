"""Detekcija hardvera (RAM/GPU) za izbor lokalnog LLM modela.

Sve provere su best-effort i nikada ne bacaju izuzetak: ako nešto ne možemo da
pročitamo (npr. nvidia-smi ne postoji), polje ostaje prazno/0.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class HardwareInfo:
    os: str = ""
    arch: str = ""
    cpu_count: int = 0
    ram_gb: float = 0.0
    gpu_name: str = ""
    vram_gb: float = 0.0
    gpu_kind: str = "none"   # nvidia | amd | intel | apple | none

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _creation_flags() -> int:
    if sys.platform == "win32":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


def _run(cmd: list[str], timeout: float = 6.0) -> str | None:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            creationflags=_creation_flags(), errors="ignore",
        )
        if proc.returncode != 0:
            return None
        return proc.stdout.strip()
    except Exception:
        return None


# --------------------------------------------------------------------------- RAM
def _total_ram_windows() -> float:
    try:
        import ctypes
        from ctypes import wintypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return stat.ullTotalPhys / (1024 ** 3)
    except Exception:
        pass
    return 0.0


def _total_ram_linux() -> float:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                kb = int(line.split()[1])
                return kb / (1024 ** 2)
    except Exception:
        pass
    return 0.0


def _total_ram_macos() -> float:
    out = _run(["sysctl", "-n", "hw.memsize"])
    if out and out.isdigit():
        return int(out) / (1024 ** 3)
    return 0.0


def total_ram_gb() -> float:
    if sys.platform == "win32":
        val = _total_ram_windows()
    elif sys.platform == "darwin":
        val = _total_ram_macos()
    else:
        val = _total_ram_linux()
    return round(val, 1) if val else 0.0


# --------------------------------------------------------------------------- GPU
def _nvidia_gpu() -> tuple[str, float] | None:
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        if candidate.exists():
            exe = str(candidate)
    if not exe:
        return None
    out = _run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], timeout=8)
    if not out:
        return None
    name = ""
    vram_mb = 0.0
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            name = name or parts[0]
            try:
                vram_mb = max(vram_mb, float(parts[1]))
            except ValueError:
                continue
    if not name:
        return None
    return name, round(vram_mb / 1024.0, 1)


def _windows_gpu() -> tuple[str, float, str]:
    ps = (
        "Get-CimInstance Win32_VideoController | "
        "ForEach-Object { $_.Name + '|' + $_.AdapterRAM }"
    )
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=10)
    if not out:
        return "", 0.0, "none"
    name = ""
    vram = 0.0
    kind = "none"
    for line in out.splitlines():
        parts = line.split("|")
        nm = parts[0].strip() if parts else ""
        if not nm:
            continue
        low = nm.lower()
        if "microsoft basic" in low or "remote" in low:
            continue
        if not name:
            name = nm
        try:
            vram = max(vram, int(parts[1]) / (1024 ** 3)) if len(parts) > 1 and parts[1].strip().isdigit() else vram
        except Exception:
            pass
        if "nvidia" in low:
            kind = "nvidia"
        elif "amd" in low or "radeon" in low:
            kind = kind if kind == "nvidia" else "amd"
        elif "intel" in low:
            kind = kind if kind in ("nvidia", "amd") else "intel"
    # AdapterRAM je 32-bitni i cesto netacan; koristi ga samo ako je mali i verodostojan.
    if vram > 4.0:
        vram = 0.0
    return name, round(vram, 1), kind


def _linux_gpu() -> tuple[str, float, str]:
    exe = shutil.which("lspci")
    if not exe:
        return "", 0.0, "none"
    out = _run([exe], timeout=5)
    if not out:
        return "", 0.0, "none"
    name = ""
    kind = "none"
    for line in out.splitlines():
        low = line.lower()
        if "vga compatible controller" in low or "3d controller" in low or "display controller" in low:
            low_name = line.split(":", 2)[-1].strip() if line.count(":") >= 2 else line
            if not name:
                name = low_name
            if "nvidia" in low:
                kind = "nvidia"
            elif "amd" in low or "advanced micro devices" in low or "radeon" in low:
                kind = kind if kind == "nvidia" else "amd"
            elif "intel" in low:
                kind = kind if kind in ("nvidia", "amd") else "intel"
    return name, 0.0, kind


def _macos_gpu(ram_gb: float) -> tuple[str, float, str]:
    out = _run(["system_profiler", "SPDisplaysDataType"], timeout=15)
    name = ""
    vram = 0.0
    if out:
        m = re.search(r"Chipset Model:\s*(.+)", out)
        if m:
            name = m.group(1).strip()
        m = re.search(r"VRAM \(Total\):\s*([0-9.]+)\s*(GB|MB)", out)
        if m:
            val = float(m.group(1))
            vram = val if m.group(2) == "GB" else val / 1024.0
    if platform.machine().lower() in ("arm64", "aarch64"):
        name = name or "Apple Silicon (unified memory)"
        # Ujedinjena memorija: za model se koristi deo RAM-a.
        vram = round(ram_gb * 0.7, 1) if ram_gb else 0.0
        return name, vram, "apple"
    return name, round(vram, 1), ("apple" if name else "none")


def detect_hardware() -> HardwareInfo:
    ram = total_ram_gb()
    gpu_name = ""
    vram = 0.0
    kind = "none"
    try:
        nv = _nvidia_gpu()
        if nv:
            gpu_name, vram = nv
            kind = "nvidia"
        elif sys.platform == "win32":
            gpu_name, vram, kind = _windows_gpu()
        elif sys.platform == "darwin":
            gpu_name, vram, kind = _macos_gpu(ram)
        else:
            gpu_name, vram, kind = _linux_gpu()
    except Exception:
        pass
    return HardwareInfo(
        os=platform.system() or sys.platform,
        arch=platform.machine() or "",
        cpu_count=os.cpu_count() or 0,
        ram_gb=ram,
        gpu_name=gpu_name,
        vram_gb=vram,
        gpu_kind=kind,
    )
