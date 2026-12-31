"""Preuzimanje GGUF modela: resumable download, SHA-256 provera i progres."""

from __future__ import annotations

import hashlib
import os
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from ..i18n import current_language, set_language, tr
from ..paths import AppPaths
from .catalog import ModelInfo, get_model

CHUNK_BYTES = 256 * 1024


class DownloadError(RuntimeError):
    pass


class DownloadCancelled(DownloadError):
    pass


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            data = fh.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def download_file(
    url: str,
    dest: Path,
    *,
    sha256: str | None = None,
    expected_size: int | None = None,
    progress: Callable[[int, int | None], None] | None = None,
    cancel_event: threading.Event | None = None,
    timeout: float = 60.0,
    user_agent: str = "RemiOS/0.1",
) -> Path:
    """Preuzmi fajl na `dest` (preko `.part`), nastavi prekinuto i proveri SHA-256."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")

    def _complete(path: Path) -> bool:
        if expected_size is not None and path.stat().st_size != expected_size:
            return False
        if sha256 is not None and sha256_file(path).lower() != sha256.lower():
            return False
        return True

    if dest.exists():
        if (expected_size is None and sha256 is None) or _complete(dest):
            if progress is not None:
                size = dest.stat().st_size
                progress(size, expected_size or size)
            return dest
        # postoji, ali neispravan/neuveren -> skini ga i kreni iznova
        try:
            dest.unlink()
        except OSError:
            pass

    resume_from = part.stat().st_size if part.exists() else 0
    if expected_size is not None and resume_from > expected_size:
        try:
            part.unlink()
        except OSError:
            pass
        resume_from = 0

    def _check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled(tr("Preuzimanje je otkazano.", "The download was cancelled."))

    headers = {"User-Agent": user_agent}
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"
    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and part.exists():
            # vec smo skinuli sve sto je server imao
            if expected_size is None or part.stat().st_size == expected_size:
                if sha256 is None or sha256_file(part).lower() == sha256.lower():
                    os.replace(part, dest)
                    return dest
            raise DownloadError(tr("HTTP 416 (opseg nije prihvacen)", "HTTP 416 (range not satisfiable)")) from exc
        raise DownloadError(f"HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise DownloadError(tr(f"Ne mogu da se povezem: {exc.reason}", f"Cannot connect: {exc.reason}")) from exc

    with resp:
        status = int(getattr(resp, "status", 200) or 200)
        if resume_from > 0 and status != 206:
            # server je ignorisao Range -> restart od nule
            resume_from = 0
        content_length = resp.headers.get("Content-Length")
        total: int | None
        if expected_size is not None:
            total = expected_size
        elif content_length and content_length.isdigit():
            total = resume_from + int(content_length)
        else:
            total = None
        mode = "ab" if resume_from > 0 else "wb"
        done = resume_from
        with open(part, mode) as fh:
            while True:
                _check_cancel()
                data = resp.read(CHUNK_BYTES)
                if not data:
                    break
                fh.write(data)
                done += len(data)
                if progress is not None:
                    progress(done, total)
            fh.flush()
            os.fsync(fh.fileno())

    if expected_size is not None and done != expected_size:
        raise DownloadError(tr(f"Velicina ne odgovara: dobijeno {done}, ocekivano {expected_size}", f"Size mismatch: got {done}, expected {expected_size}"))
    if sha256 is not None:
        got = sha256_file(part)
        if got.lower() != sha256.lower():
            try:
                part.unlink()
            except OSError:
                pass
            raise DownloadError(tr("SHA-256 se ne poklapa; fajl je ostecen i bice ponovo preuzet.", "SHA-256 mismatch; the file is corrupted and will be downloaded again."))
    os.replace(part, dest)
    return dest


class ModelDownloader:
    """Jedno aktivno preuzimanje modela u pozadinskom thread-u."""

    def __init__(self, paths: AppPaths):
        self.paths = paths
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._state: dict = {
            "active": False,
            "model_id": None,
            "done_bytes": 0,
            "total_bytes": 0,
            "percent": 0.0,
            "error": None,
            "message": "",
        }

    # ------------------------------------------------------------------ upiti
    def model_path(self, model_id: str) -> Path:
        info = get_model(model_id)
        if info is None:
            raise DownloadError(tr(f"Nepoznat model: {model_id}", f"Unknown model: {model_id}"))
        return self.paths.models_dir / info.filename

    def is_downloaded(self, model_id: str) -> bool:
        info = get_model(model_id)
        if info is None:
            return False
        path = self.paths.models_dir / info.filename
        try:
            return path.exists() and path.stat().st_size == info.size_bytes
        except OSError:
            return False

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    # ------------------------------------------------------------------ akcije
    def start(self, model_id: str) -> bool:
        """Pokreni preuzimanje; vrati True ako je novi download poceo."""
        info = get_model(model_id)
        if info is None:
            raise DownloadError(tr(f"Nepoznat model: {model_id}", f"Unknown model: {model_id}"))
        with self._lock:
            if self._state.get("active"):
                if self._state.get("model_id") == model_id:
                    return False
                raise DownloadError(tr("Drugo preuzimanje je vec u toku.", "Another download is already running."))
            if self.is_downloaded(model_id):
                self._state = {
                    "active": False, "model_id": model_id,
                    "done_bytes": info.size_bytes, "total_bytes": info.size_bytes,
                    "percent": 100.0, "error": None, "message": tr("Model je vec preuzet.", "The model is already downloaded."),
                }
                return False
            self._cancel.clear()
            self._state = {
                "active": True, "model_id": model_id,
                "done_bytes": 0, "total_bytes": info.size_bytes,
                "percent": 0.0, "error": None, "message": tr("Preuzimam model...", "Downloading the model..."),
            }
            lang = current_language()
            self._thread = threading.Thread(
                target=self._run, args=(info, lang), daemon=True, name=f"remi-download-{model_id}"
            )
            self._thread.start()
            return True

    def cancel(self) -> None:
        with self._lock:
            if self._state.get("active"):
                self._cancel.set()

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t is not None:
            t.join(timeout)

    # ------------------------------------------------------------------ worker
    def _run(self, info: ModelInfo, lang: str | None = None) -> None:
        set_language(lang or current_language())

        def on_progress(done: int, total: int | None) -> None:
            with self._lock:
                self._state["done_bytes"] = done
                if total:
                    self._state["total_bytes"] = total
                tot = self._state["total_bytes"] or info.size_bytes
                self._state["percent"] = round(min(100.0, done * 100.0 / tot), 1) if tot else 0.0

        try:
            self.paths.ensure()
            download_file(
                info.url,
                self.model_path(info.id),
                sha256=info.sha256,
                expected_size=info.size_bytes,
                progress=on_progress,
                cancel_event=self._cancel,
            )
            with self._lock:
                self._state.update(
                    active=False, done_bytes=info.size_bytes, total_bytes=info.size_bytes,
                    percent=100.0, error=None, message=tr("Model je preuzet.", "The model is downloaded."),
                )
        except DownloadCancelled:
            with self._lock:
                self._state.update(active=False, error=None, message=tr("Preuzimanje je otkazano.", "The download was cancelled."))
        except Exception as exc:  # noqa: BLE001 - prikazi korisniku u wizard-u
            with self._lock:
                self._state.update(active=False, error=str(exc)[:300], message=tr("Greska pri preuzimanju.", "Error while downloading."))
