"""Remi OS Pro licenca preko Creem licencnih kljuceva.

Core je besplatan i open source. Pro licenca je jedan Creem kljuc (kupovina preko
checkout linka na sajtu); aplikacija proverava kljuc direktno kod Creem-a preko
client endpointa (/v1/client/licenses/*, bez API key-a — API key se NIKAD ne stavlja
u aplikaciju). Ako mreza nije dostupna, poslednje uspesno stanje vazi jos GRACE_DAYS
dana (offline grace), pa provera ne zakljucava korisnika zbog privremenog prekida.

Konfiguracija preko env varijabli (za test/produkciju):
- REMI_CREEM_API          (podrazumevano https://api.creem.io; test: https://test-api.creem.io)
- REMI_CREEM_PRODUCT_ID   (opciono: ako je zadat, kljuc mora biti za taj proizvod)
- REMI_LICENSE_INSTANCE_NAME (opciono: naziv uredjaja; podrazumevano hostname)

Stanje se cuva u <podaci>/data/license.json (chmod 600).
"""

from __future__ import annotations

import json
import os
import socket
import tempfile
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from .i18n import tr

DEFAULT_API_BASE = "https://api.creem.io"
GRACE_DAYS = 14
GRACE_SECONDS = GRACE_DAYS * 86400
TIMEOUT_SECONDS = 12.0


class LicenseError(RuntimeError):
    """Greska aktivacije/provere licence (poruka je za korisnika)."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def _now() -> float:
    return time.time()


def _iso(ts: Any) -> str | None:
    try:
        value = float(ts)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return datetime.fromtimestamp(value, tz=timezone.utc).isoformat()


def mask_key(key: str) -> str:
    key = (key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:4] + "..." + key[-4:]


class LicenseManager:
    """Upravljanje Pro licencom (Creem client license API + lokalno stanje)."""

    def __init__(self, paths):
        self.paths = paths
        self.path = paths.license_file

    # ------------------------------------------------------------ konfiguracija
    def api_base(self) -> str:
        return (os.environ.get("REMI_CREEM_API", "") or DEFAULT_API_BASE).strip().rstrip("/")

    def product_id(self) -> str:
        return (os.environ.get("REMI_CREEM_PRODUCT_ID", "") or "").strip()

    def _instance_name(self) -> str:
        name = (os.environ.get("REMI_LICENSE_INSTANCE_NAME", "") or "").strip()
        if not name:
            try:
                name = socket.gethostname()
            except OSError:
                name = ""
        return name or "Remi OS device"

    # ------------------------------------------------------------ lokalno stanje
    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:  # noqa: BLE001
            pass
        return {}

    def _save(self, data: dict) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".license-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def _clear(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass

    # ------------------------------------------------------------ Creem API
    def _request(self, path: str, payload: dict) -> tuple[int, dict]:
        url = self.api_base() + path
        try:
            resp = httpx.post(url, json=payload, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            raise LicenseError(tr(f"Creem nije dostupan: {exc}", f"Creem is unreachable: {exc}"), code=502) from exc
        try:
            data = resp.json()
        except Exception:  # noqa: BLE001
            data = {}
        if not isinstance(data, dict):
            data = {"message": [str(data)]}
        return resp.status_code, data

    @staticmethod
    def _error_text(status: int, data: dict) -> str:
        msg = data.get("message")
        if isinstance(msg, list):
            msg = "; ".join(str(x) for x in msg)
        if not msg:
            msg = data.get("error") or f"HTTP {status}"
        return str(msg)

    @staticmethod
    def _http_code(status: int) -> int:
        if status == 429 or status >= 500:
            return 502
        return 400

    # ------------------------------------------------------------ javne akcije
    def status(self) -> dict:
        """Kesirano stanje (bez mreze) za UI/API."""
        state = self.load()
        key = str(state.get("key") or "")
        if not key:
            return {
                "pro": False,
                "state": "none",
                "message": tr("Nema licencnog kljuca (Core je besplatan i open source).", "No license key (Core is free and open source)."),
                "key_masked": "",
                "instance_name": "",
                "product_id": "",
                "last_checked": None,
                "valid_until": None,
                "activated_at": None,
                "offline": False,
            }
        stored = str(state.get("status") or "inactive")
        valid_until = state.get("last_valid_until")
        now = _now()
        try:
            in_grace = bool(valid_until) and now <= float(valid_until)
        except (TypeError, ValueError):
            in_grace = False
        last_error = str(state.get("last_error") or "")
        if stored == "active" and in_grace:
            return {
                "pro": True,
                "state": "active",
                "message": tr("Pro licenca je aktivna.", "Pro license is active.") + (tr(" (provereno offline, vazi do isteka grace perioda)", " (offline check, valid until the grace period ends)") if last_error else ""),
                "key_masked": mask_key(key),
                "instance_name": str(state.get("instance_name") or ""),
                "product_id": str(state.get("product_id") or ""),
                "last_checked": _iso(state.get("last_checked")),
                "valid_until": _iso(valid_until),
                "activated_at": _iso(state.get("activated_at")),
                "offline": bool(last_error),
            }
        if stored == "active":
            return {
                "pro": False,
                "state": "expired_offline",
                "message": tr("Provera licence je istekla (offline). Povezi se na internet i proveri licencu.", "The license check has expired (offline). Connect to the internet and check the license."),
                "key_masked": mask_key(key),
                "instance_name": str(state.get("instance_name") or ""),
                "product_id": str(state.get("product_id") or ""),
                "last_checked": _iso(state.get("last_checked")),
                "valid_until": _iso(valid_until),
                "activated_at": _iso(state.get("activated_at")),
                "offline": True,
            }
        return {
            "pro": False,
            "state": "invalid",
            "message": last_error or tr("Licenca nije aktivna.", "License is not active."),
            "key_masked": mask_key(key),
            "instance_name": str(state.get("instance_name") or ""),
            "product_id": str(state.get("product_id") or ""),
            "last_checked": _iso(state.get("last_checked")),
            "valid_until": _iso(valid_until),
            "activated_at": _iso(state.get("activated_at")),
            "offline": False,
        }

    def activate(self, key: str, instance_name: str | None = None) -> dict:
        """Aktiviraj Creem kljuc na ovom uredjaju (jedan API poziv)."""
        key = (key or "").strip()
        if not key:
            raise LicenseError(tr("Unesi licencni kljuc.", "Enter a license key."))
        name = (instance_name or "").strip() or self._instance_name()
        status, data = self._request(
            "/v1/client/licenses/activate", {"key": key, "instance_name": name}
        )
        if status != 200 or not (data.get("instance") or {}).get("id"):
            raise LicenseError(self._error_text(status, data), code=self._http_code(status))
        inst_id = str((data.get("instance") or {}).get("id"))
        product = str(data.get("product_id") or "")
        expected = self.product_id()
        if expected and product and product != expected:
            raise LicenseError(tr("Ovaj kljuc nije za Remi OS Pro proizvod.", "This key is not for the Remi OS Pro product."), code=400)
        now = _now()
        self._save({
            "key": key,
            "instance_id": inst_id,
            "instance_name": name,
            "product_id": product,
            "status": "active",
            "last_checked": now,
            "last_valid_until": now + GRACE_SECONDS,
            "activated_at": now,
            "last_error": "",
        })
        return self.status()

    def validate(self, force: bool = True) -> dict:
        """Proveri kljuc kod Creem-a; na mreznu gresku zadrzi prethodno stanje (grace)."""
        state = self.load()
        key = str(state.get("key") or "")
        if not key:
            return self.status()
        inst_id = str(state.get("instance_id") or "")
        payload: dict[str, Any] = {"key": key}
        if inst_id:
            payload["instance_id"] = inst_id
        now = _now()
        try:
            status, data = self._request("/v1/client/licenses/validate", payload)
        except LicenseError as exc:
            # mreza/429/5xx: ne zakljucavaj odmah — vazi prethodno stanje do grace roka
            state["last_error"] = str(exc)
            self._save(state)
            return self.status()
        if status in (404, 400):
            state.update({
                "status": "invalid",
                "last_checked": now,
                "last_error": self._error_text(status, data) or tr("Creem ne prepoznaje ovaj kljuc.", "Creem does not recognise this key."),
            })
            self._save(state)
            return self.status()
        if status != 200:
            state["last_error"] = self._error_text(status, data)
            self._save(state)
            return self.status()

        lic_status = str(data.get("status") or "")
        inst = data.get("instance") or {}
        inst_status = str(inst.get("status") or "")
        product = str(data.get("product_id") or "")
        expected = self.product_id()
        valid_key = lic_status in ("active", "inactive")
        valid_inst = (inst_status == "active") if inst_id else True
        valid_product = (not expected) or (not product) or (product == expected)
        if valid_key and valid_inst and valid_product:
            state.update({
                "status": "active",
                "product_id": product or str(state.get("product_id") or ""),
                "last_checked": now,
                "last_valid_until": now + GRACE_SECONDS,
                "last_error": "",
            })
        else:
            detail = f"status={lic_status or '?'}"
            if inst_id:
                detail += tr(f", uredjaj={inst_status or '?'}", f", device={inst_status or '?'}")
            if not valid_product:
                detail += tr(", pogresan proizvod", ", wrong product")
            state.update({
                "status": "invalid",
                "last_checked": now,
                "last_error": tr("Licenca nije aktivna (", "License is not active (") + detail + ").",
            })
        self._save(state)
        return self.status()

    def deactivate(self) -> dict:
        """Oslobodi aktivaciju na ovom uredjaju (kljuc ostaje kod korisnika za druge uredjaje)."""
        state = self.load()
        key = str(state.get("key") or "")
        inst_id = str(state.get("instance_id") or "")
        if key and inst_id:
            status, data = self._request(
                "/v1/client/licenses/deactivate", {"key": key, "instance_id": inst_id}
            )
            if status not in (200, 404) and not (status == 400 and "already" in self._error_text(status, data).lower()):
                raise LicenseError(self._error_text(status, data), code=self._http_code(status))
        self._clear()
        return self.status()

    def is_pro(self) -> bool:
        """Da li je Pro trenutno aktivan (cached/grace stanje, bez mreznog poziva)."""
        return bool(self.status().get("pro"))
