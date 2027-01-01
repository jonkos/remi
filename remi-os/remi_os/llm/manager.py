"""Upravljanje lokalnim LLM backend-om.

Podrzani backend-i:
- builtin  : ugradjen llama-server (llama.cpp) + GGUF model iz kataloga
- ollama   : postojeca Ollama instalacija (127.0.0.1:11434)
- lmstudio : postojeca LM Studio instalacija (127.0.0.1:1234)
- remote   : bilo koji OpenAI-kompatibilni endpoint (base_url + api_key)
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..config import Config
from ..hardware import detect_hardware
from ..i18n import tr
from ..paths import AppPaths, bundled_bin_dir
from ..robot_language import get_robot_language
from .catalog import ModelInfo, get_model

OLLAMA_BASE = "http://127.0.0.1:11434/v1"
LMSTUDIO_BASE = "http://127.0.0.1:1234/v1"


@dataclass
class BackendInfo:
    backend: str
    available: bool
    detail: str = ""
    models: list[str] = field(default_factory=list)
    base_url: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend, "available": self.available, "detail": self.detail,
            "models": list(self.models), "base_url": self.base_url,
        }


def _creation_flags() -> int:
    if sys.platform == "win32":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


def openai_models(base_url: str, api_key: str = "local", timeout: float = 2.5) -> tuple[bool, str, list[str]]:
    """Proveri OpenAI-kompatibilni endpoint: GET {base_url}/models."""
    if not base_url:
        return False, tr("base_url nije podesen", "base_url is not configured"), []
    url = base_url.rstrip("/") + "/models"
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.get(url, headers={"Authorization": f"Bearer {api_key or 'local'}"})
        if r.status_code != 200:
            return False, f"HTTP {r.status_code}", []
        try:
            data = r.json()
        except ValueError:
            return True, "ok", []
        models = []
        for item in data.get("data", []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and item.get("id"):
                models.append(str(item["id"]))
        return True, "ok", models
    except Exception as exc:  # noqa: BLE001
        return False, tr(f"nedostupan ({type(exc).__name__})", f"unavailable ({type(exc).__name__})"), []


def _ollama_models(base_url: str = "http://127.0.0.1:11434", timeout: float = 2.0) -> list[str] | None:
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.get(base_url.rstrip("/") + "/api/tags")
        if r.status_code != 200:
            return None
        data = r.json()
        return [str(m.get("name")) for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
    except Exception:  # noqa: BLE001
        return None


class LLMManager:
    """Nadzire izabrani LLM backend i proces ugradjenog llama-server-a."""

    def __init__(self, config: Config, paths: AppPaths):
        self.config = config
        self.paths = paths
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._log_fh = None
        self._last_error = ""

    # ------------------------------------------------------------------ binarij
    def find_llama_server(self) -> Path | None:
        names = ["llama-server.exe", "llama-server"] if sys.platform == "win32" else ["llama-server"]
        candidates: list[Path] = []
        for name in names:
            candidates.append(bundled_bin_dir() / name)
            candidates.append(self.paths.root / "bin" / name)
            if getattr(sys, "frozen", False):
                candidates.append(Path(sys.executable).resolve().parent / "_internal" / "bin" / name)
        for c in candidates:
            try:
                if c.is_file():
                    return c
            except OSError:
                continue
        # PATH fallback (dev masine)
        import shutil
        for name in names:
            found = shutil.which(name)
            if found:
                return Path(found)
        return None

    # ------------------------------------------------------------------ model
    def resolve_model_path(self, model_id: str | None = None) -> Path | None:
        """Putanja do GGUF fajla za builtin model (catalog id ili direktna putanja)."""
        mid = (model_id or self.config.llm.model or "").strip()
        if not mid:
            return None
        info: ModelInfo | None = get_model(mid)
        if info is not None:
            return self.paths.models_dir / info.filename
        p = Path(mid).expanduser()
        if p.suffix.lower() == ".gguf":
            if not p.is_absolute():
                p = self.paths.models_dir / p
            return p
        return None

    def model_downloaded(self, model_id: str | None = None) -> bool:
        p = self.resolve_model_path(model_id)
        return bool(p and p.is_file() and p.stat().st_size > 0)

    # ------------------------------------------------------------------ url/kljuc
    def effective_base_url(self) -> str:
        return self.config.effective_llm_base_url()

    def effective_api_key(self) -> str:
        return self.config.effective_llm_api_key()

    def effective_model(self) -> str:
        return (self.config.llm.model or "").strip()

    # ------------------------------------------------------------------ status
    def _builtin_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict[str, Any]:
        cfg = self.config.llm
        base = self.effective_base_url()
        available, detail, models = openai_models(base, self.effective_api_key(), timeout=2.0)
        running = self._builtin_running() if cfg.backend == "builtin" else None
        if cfg.backend == "builtin" and not running:
            available = False
            detail = self._last_error or tr("llama-server nije pokrenut", "llama-server is not running")
        if cfg.backend == "builtin" and running and available and self._last_error:
            self._last_error = ""
        return {
            "backend": cfg.backend,
            "available": bool(available),
            "base_url": base,
            "model": self.effective_model(),
            "detail": detail if available else (self._last_error or detail),
            "running": running,
            "models": models,
        }

    def probe_backends(self) -> dict[str, BackendInfo]:
        out: dict[str, BackendInfo] = {}
        bin_path = self.find_llama_server()
        model_path = self.resolve_model_path()
        detail = []
        if bin_path is None:
            detail.append(tr("llama-server binar nije pronadjen", "llama-server binary not found"))
        if model_path is None:
            detail.append(tr("model nije izabran", "no model selected"))
        elif not model_path.is_file():
            detail.append(tr(f"model fajl ne postoji: {model_path.name}", f"model file does not exist: {model_path.name}"))
        out["builtin"] = BackendInfo(
            "builtin", bool(bin_path and model_path and model_path.is_file()),
            detail="; ".join(detail) or tr("spremno", "ready"), base_url=self.config.effective_llm_base_url()
            if self.config.llm.backend == "builtin" else f"http://127.0.0.1:{self.config.llm.port}/v1",
        )
        ollama = _ollama_models()
        out["ollama"] = BackendInfo(
            "ollama", ollama is not None,
            detail=tr("radi", "running") if ollama is not None else tr("Ollama nije pronadjena", "Ollama not found"),
            models=ollama or [], base_url=OLLAMA_BASE,
        )
        lms_ok, lms_detail, lms_models = openai_models(LMSTUDIO_BASE, "lm-studio", timeout=2.0)
        out["lmstudio"] = BackendInfo(
            "lmstudio", lms_ok,
            detail=tr("radi", "running") if lms_ok else tr("LM Studio nije pronadjen", "LM Studio not found"),
            models=lms_models, base_url=LMSTUDIO_BASE,
        )
        remote_ok, remote_detail, remote_models = openai_models(self.config.llm.base_url, self.effective_api_key(), timeout=2.0)
        out["remote"] = BackendInfo(
            "remote", remote_ok,
            detail=tr("radi", "running") if remote_ok else (remote_detail if self.config.llm.base_url else tr("base_url nije podesen", "base_url is not configured")),
            models=remote_models, base_url=self.config.llm.base_url,
        )
        return out

    # ------------------------------------------------------------------ start/stop
    def start_backend(self, wait: bool = True, timeout: float = 180.0) -> bool:
        cfg = self.config.llm
        if cfg.backend != "builtin":
            # Ollama/LM Studio/remote: nista ne pokrecemo, samo proveravamo.
            ok, detail, _ = openai_models(self.effective_base_url(), self.effective_api_key(), timeout=3.0)
            self._last_error = "" if ok else detail
            return ok
        with self._lock:
            if self._builtin_running():
                return True
            self._last_error = ""
            bin_path = self.find_llama_server()
            if bin_path is None:
                self._last_error = tr("llama-server binar nije pronadjen (bin/llama-server(.exe)).", "llama-server binary not found (bin/llama-server(.exe)).")
                return False
            model_path = self.resolve_model_path()
            if model_path is None or not model_path.is_file():
                self._last_error = tr("Model nije preuzet ili nije izabran.", "The model is not downloaded or not selected.")
                return False
            hw = detect_hardware()
            ngl = cfg.gpu_layers
            if ngl is None:
                info = get_model(cfg.model) if cfg.model else None
                if info is not None:
                    # Svi slojevi na GPU samo ako VRAM stvarno moze da nosi model.
                    from .catalog import fits_on_gpu

                    ngl = 99 if fits_on_gpu(info, hw) else 0
                else:
                    ngl = 99 if hw.vram_gb >= 4 else 0
            cmd = [
                str(bin_path),
                "-m", str(model_path),
                "--host", "127.0.0.1",
                "--port", str(cfg.port),
                "--ctx-size", str(int(cfg.context_size)),
                "--n-gpu-layers", str(int(ngl)),
                "--parallel", "1",
                "--jinja",
            ]
            self.paths.ensure()
            try:
                self._log_fh = open(self.paths.llama_log, "ab")
                self._proc = subprocess.Popen(
                    cmd, cwd=str(self.paths.root),
                    stdout=self._log_fh, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, creationflags=_creation_flags(),
                )
            except Exception as exc:  # noqa: BLE001
                self._last_error = tr(f"Ne mogu da pokrenem llama-server: {exc}", f"Cannot start llama-server: {exc}")
                self._proc = None
                return False
        if not wait:
            return True
        ok = self._wait_ready(timeout)
        if not ok and not self._last_error:
            self._last_error = (tr("llama-server se nije podigao na vreme", "llama-server did not start in time")
                                + self._log_tail())
        return ok

    def _wait_ready(self, timeout: float) -> bool:
        deadline = time.monotonic() + max(1.0, timeout)
        base = f"http://127.0.0.1:{self.config.llm.port}"
        while time.monotonic() < deadline:
            proc = self._proc
            if proc is None:
                # stop_backend je u medjuvremenu zaustavio proces
                self._last_error = tr("llama-server je zaustavljen", "llama-server was stopped")
                return False
            if proc.poll() is not None:
                self._last_error = tr(f"llama-server je izasao (kod {proc.returncode})", f"llama-server exited (code {proc.returncode})") + self._log_tail()
                return False
            try:
                r = httpx.get(base + "/health", timeout=1.5)
                if r.status_code == 200:
                    return True
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)
        return False

    def _log_tail(self, n: int = 6) -> str:
        try:
            lines = self.paths.llama_log.read_text(errors="ignore").splitlines()[-n:]
            return (" | " + " | ".join(lines)) if lines else ""
        except OSError:
            return ""

    def stop_backend(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            try:
                if self._log_fh is not None:
                    self._log_fh.close()
            except OSError:
                pass
            self._log_fh = None

    def restart_backend(self, wait: bool = True, timeout: float = 180.0) -> bool:
        self.stop_backend()
        return self.start_backend(wait=wait, timeout=timeout)

    def shutdown(self) -> None:
        self.stop_backend()

    # ------------------------------------------------------------------ test
    def test_chat(self, prompt: str | None = None, timeout: float = 120.0) -> dict[str, Any]:
        info = get_robot_language(getattr(self.config.robot, "language", "en"))
        if prompt is None:
            prompt = str(info["test_llm_prompt"])
        base = self.effective_base_url()
        if not base:
            return {"ok": False, "reply": "", "error": tr("LLM base_url nije podesen.", "LLM base_url is not configured.")}
        model = self.effective_model()
        if self.config.llm.backend == "builtin" and not self._builtin_running():
            ok = self.start_backend(wait=True, timeout=150.0)
            if not ok:
                return {"ok": False, "reply": "", "error": self._last_error or tr("llama-server nije pokrenut.", "llama-server is not running.")}
        payload = {
            "model": model or "local",
            "messages": [
                {"role": "system", "content": str(info["test_chat_system"])},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
            "max_tokens": 80,
            "stream": False,
        }
        if self.config.llm.reasoning_effort:
            payload["reasoning_effort"] = self.config.llm.reasoning_effort
        try:
            with httpx.Client(timeout=timeout) as client:
                r = client.post(
                    base.rstrip("/") + "/chat/completions", json=payload,
                    headers={"Authorization": f"Bearer {self.effective_api_key()}"},
                )
            if r.status_code != 200:
                return {"ok": False, "reply": "", "error": tr(f"LLM je vratio HTTP {r.status_code}: {r.text[:200]}", f"LLM returned HTTP {r.status_code}: {r.text[:200]}")}
            data = r.json()
            reply = ""
            try:
                reply = (data["choices"][0]["message"].get("content") or "").strip()
            except Exception:  # noqa: BLE001
                reply = ""
            if not reply:
                return {"ok": False, "reply": "", "error": tr("LLM je vratio prazan odgovor.", "LLM returned an empty answer.")}
            return {"ok": True, "reply": reply, "error": ""}
        except httpx.TimeoutException:
            return {"ok": False, "reply": "", "error": tr("LLM nije odgovorio na vreme (timeout).", "LLM did not answer in time (timeout).")}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reply": "", "error": tr(f"LLM greska: {exc}", f"LLM error: {exc}")}
