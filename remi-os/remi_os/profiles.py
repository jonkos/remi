"""Profili dece: memorija po detetu + aktivan profil (Core: 1, Pro: do 4).

Podaci se cuvaju u ``<podaci>/data/profiles.json`` (chmod 600, atomski upis).
Stari ``data/memory.json`` se pri prvom ucitavanju migrira u prvi profil
(id ``default``) i zatim uklanja da ne ostane duplirana kopija.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
from datetime import datetime, timezone
from typing import Any

from .i18n import tr

FREE_PROFILE_LIMIT = 1
PRO_PROFILE_LIMIT = 4
DEFAULT_PROFILE_ID = "default"
MAX_NAME_LEN = 40
MAX_AGE_LEN = 20


class ProfileError(ValueError):
    """Greska profila (poruka je za korisnika)."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_name() -> str:
    return tr("Dete 1", "Child 1")


def _default_names() -> set[str]:
    return {"Dete 1", "Child 1"}


def _clean_name(value: Any) -> str:
    name = " ".join(str(value or "").split()).strip()
    if not name:
        raise ProfileError(tr("Unesi ime deteta.", "Enter the child's name."))
    if len(name) > MAX_NAME_LEN:
        raise ProfileError(tr(
            f"Ime deteta je predugačko (max {MAX_NAME_LEN} znakova).",
            f"The child's name is too long (max {MAX_NAME_LEN} characters).",
        ))
    return name


def _clean_age(value: Any) -> str:
    age = " ".join(str(value or "").split()).strip()
    if len(age) > MAX_AGE_LEN:
        raise ProfileError(tr(
            f"Uzrast je predugačak (max {MAX_AGE_LEN} znakova).",
            f"The age is too long (max {MAX_AGE_LEN} characters).",
        ))
    return age


def _str_list(value: Any, limit: int, item_len: int = 160) -> list[str]:
    if not isinstance(value, list):
        return []
    out = [str(x).strip()[:item_len] for x in value if isinstance(x, str) and str(x).strip()]
    return out[-limit:]


class ProfileStore:
    """Jedan izvor istine za profile dece i njihovu memoriju."""

    def __init__(self, paths):
        self.paths = paths
        self.path = paths.profiles_file
        self._lock = threading.RLock()

    # ------------------------------------------------------------ upis/citanje
    def _save(self, data: dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".profiles-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def _new_default(self, name: str | None = None, child_name: str = "", age: str = "",
                     interests: list[str] | None = None, facts: list[str] | None = None,
                     last_story: str = "") -> dict[str, Any]:
        return {
            "id": DEFAULT_PROFILE_ID,
            "name": (name or child_name or _default_name())[:MAX_NAME_LEN],
            "child_name": (child_name or "")[:MAX_NAME_LEN],
            "age": age[:MAX_AGE_LEN],
            "interests": list(interests or [])[-20:],
            "facts": list(facts or [])[-30:],
            "last_story": last_story[:500],
            "created_at": _now_iso(),
        }

    def _migrate_legacy(self) -> dict[str, Any]:
        mem: dict[str, Any] = {}
        try:
            raw = json.loads(self.paths.memory_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                mem = raw
        except Exception:  # noqa: BLE001
            mem = {}
        child_name = str(mem.get("child_name") or "").strip()[:MAX_NAME_LEN]
        prof = self._new_default(
            child_name=child_name,
            age=str(mem.get("age") or "").strip(),
            interests=_str_list(mem.get("interests"), 20),
            facts=_str_list(mem.get("facts"), 30),
            last_story=str(mem.get("last_story") or "")[:500],
        )
        data = {"version": 1, "active_id": DEFAULT_PROFILE_ID, "profiles": [prof]}
        self._save(data)
        # Migrirano u profiles.json; stari memory.json vise nije izvor istine.
        try:
            if self.paths.memory_file.exists():
                self.paths.memory_file.unlink()
        except OSError:
            pass
        return data

    def _load(self) -> dict[str, Any]:
        """Ucitaj (uz migraciju starog memory.json). Mora se zvati pod lock-om."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            raw = None
        if not isinstance(raw, dict) or not isinstance(raw.get("profiles"), list) or not raw["profiles"]:
            return self._migrate_legacy()
        profiles = []
        for p in raw["profiles"]:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or "").strip()
            if not pid:
                continue
            profiles.append({
                "id": pid,
                "name": (str(p.get("name") or "").strip() or _default_name())[:MAX_NAME_LEN],
                "child_name": str(p.get("child_name") or "")[:MAX_NAME_LEN],
                "age": str(p.get("age") or "")[:MAX_AGE_LEN],
                "interests": _str_list(p.get("interests"), 20),
                "facts": _str_list(p.get("facts"), 30),
                "last_story": str(p.get("last_story") or "")[:500],
                "created_at": str(p.get("created_at") or _now_iso()),
            })
        if not profiles:
            return self._migrate_legacy()
        active = str(raw.get("active_id") or "").strip()
        if active not in {p["id"] for p in profiles}:
            active = profiles[0]["id"]
        return {"version": 1, "active_id": active, "profiles": profiles}

    # ------------------------------------------------------------ javni upiti
    def list_profiles(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(p) for p in self._load()["profiles"]]

    def active_id(self) -> str:
        with self._lock:
            return str(self._load()["active_id"])

    def active_profile(self) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            for p in data["profiles"]:
                if p["id"] == data["active_id"]:
                    return dict(p)
            return dict(data["profiles"][0])

    def get(self, profile_id: str) -> dict[str, Any] | None:
        with self._lock:
            data = self._load()
            for p in data["profiles"]:
                if p["id"] == profile_id:
                    return dict(p)
            return None

    def count(self) -> int:
        with self._lock:
            return len(self._load()["profiles"])

    # ------------------------------------------------------------ memorija (engine)
    def memory(self, profile_id: str | None = None) -> dict[str, Any]:
        """Memorija u obliku koji engine/system_prompt ocekuje."""
        with self._lock:
            data = self._load()
            p = self._find(data, profile_id or data["active_id"])
            if p is None:
                p = self._find(data, data["active_id"]) or data["profiles"][0]
            return {
                "child_name": p.get("child_name") or "",
                "age": p.get("age") or "",
                "interests": list(p.get("interests") or []),
                "facts": list(p.get("facts") or []),
                "last_story": p.get("last_story") or "",
            }

    def set_memory(self, mem: dict[str, Any], profile_id: str | None = None) -> None:
        """Upisi memoriju (child_name/age/interests/facts/last_story) u profil."""
        if not isinstance(mem, dict):
            return
        with self._lock:
            data = self._load()
            pid = profile_id or data["active_id"]
            p = self._find(data, pid)
            if p is None:
                return
            if "child_name" in mem:
                name = str(mem.get("child_name") or "").strip()[:MAX_NAME_LEN]
                p["child_name"] = name
                if name and p.get("name") in _default_names() | {""}:
                    p["name"] = name
            if "age" in mem:
                # Memorija moze doci iz LLM ekstrakcije (do 60 znakova); samo skrati, ne baci gresku.
                p["age"] = " ".join(str(mem.get("age") or "").split()).strip()[:MAX_AGE_LEN]
            if "interests" in mem:
                p["interests"] = _str_list(mem.get("interests"), 20)
            if "facts" in mem:
                p["facts"] = _str_list(mem.get("facts"), 30)
            if "last_story" in mem:
                p["last_story"] = str(mem.get("last_story") or "")[:500]
            self._save(data)

    # ------------------------------------------------------------ mutacije (API)
    @staticmethod
    def _find(data: dict[str, Any], profile_id: str) -> dict[str, Any] | None:
        for p in data["profiles"]:
            if p["id"] == profile_id:
                return p
        return None

    def select(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            p = self._find(data, str(profile_id or ""))
            if p is None:
                raise ProfileError(tr("Profil nije pronadjen.", "Profile not found."), code=404)
            data["active_id"] = p["id"]
            self._save(data)
            return dict(p)

    def create(self, name: Any, age: Any = "", *, pro: bool = False) -> dict[str, Any]:
        clean_name = _clean_name(name)
        clean_age = _clean_age(age)
        with self._lock:
            data = self._load()
            limit = PRO_PROFILE_LIMIT if pro else FREE_PROFILE_LIMIT
            if len(data["profiles"]) >= limit:
                raise ProfileError(tr(
                    "Core podržava 1 profil. Za više dece (do 4) aktiviraj Remi OS Pro licencu.",
                    "Core supports 1 child profile. Activate Remi OS Pro to add up to 4 profiles.",
                ), code=402)
            pid = f"p_{secrets.token_hex(4)}"
            while self._find(data, pid) is not None:
                pid = f"p_{secrets.token_hex(4)}"
            profile = {
                "id": pid,
                "name": clean_name,
                "child_name": clean_name,
                "age": clean_age,
                "interests": [],
                "facts": [],
                "last_story": "",
                "created_at": _now_iso(),
            }
            data["profiles"].append(profile)
            self._save(data)
            return dict(profile)

    def update(self, profile_id: str, name: Any = None, age: Any = None) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            p = self._find(data, str(profile_id or ""))
            if p is None:
                raise ProfileError(tr("Profil nije pronadjen.", "Profile not found."), code=404)
            if name is not None:
                clean_name = _clean_name(name)
                p["name"] = clean_name
                p["child_name"] = clean_name
            if age is not None:
                p["age"] = _clean_age(age)
            self._save(data)
            return dict(p)

    def delete(self, profile_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._load()
            p = self._find(data, str(profile_id or ""))
            if p is None:
                raise ProfileError(tr("Profil nije pronadjen.", "Profile not found."), code=404)
            if len(data["profiles"]) <= 1:
                raise ProfileError(tr(
                    "Najmanje jedan profil mora ostati.",
                    "At least one profile must remain.",
                ), code=400)
            data["profiles"] = [x for x in data["profiles"] if x["id"] != p["id"]]
            if data["active_id"] == p["id"]:
                data["active_id"] = data["profiles"][0]["id"]
            self._save(data)
            return dict(p)
