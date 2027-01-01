"""Testovi za profile dece (Core: 1, Pro: do 4), memoriju po profilu i API/companion."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from remi_os.app import create_app
from remi_os.config import Config
from remi_os.engine import RemiEngine
from remi_os.paths import AppPaths
from remi_os.profiles import (
    DEFAULT_PROFILE_ID,
    FREE_PROFILE_LIMIT,
    PRO_PROFILE_LIMIT,
    ProfileError,
    ProfileStore,
)
from remi_os.runtime import build_runtime


class FakeLLM:
    def effective_base_url(self) -> str:
        return "http://127.0.0.1:9/v1"

    def effective_api_key(self) -> str:
        return "local"


def _paths(tmp_path) -> AppPaths:
    paths = AppPaths(tmp_path / "RemiOS")
    paths.ensure()
    return paths


def _engine(tmp_path, paths=None) -> RemiEngine:
    paths = paths or _paths(tmp_path)
    cfg = Config()
    cfg.tts.engine = "none"
    cfg.parental.bedtime_start = ""
    cfg.parental.bedtime_end = ""
    return RemiEngine(cfg, paths, FakeLLM())


# ---------------------------------------------------------------------------
# ProfileStore
# ---------------------------------------------------------------------------
def test_store_creates_default_profile(tmp_path):
    paths = _paths(tmp_path)
    store = ProfileStore(paths)
    items = store.list_profiles()
    assert len(items) == 1
    assert items[0]["id"] == DEFAULT_PROFILE_ID
    assert items[0]["name"] == "Child 1"
    assert store.active_id() == DEFAULT_PROFILE_ID
    assert store.memory() == {
        "child_name": "", "age": "", "interests": [], "facts": [], "last_story": "",
    }
    assert paths.profiles_file.is_file()
    assert paths.profiles_file.stat().st_mode & 0o777 == 0o600


def test_store_migrates_legacy_memory_json(tmp_path):
    paths = _paths(tmp_path)
    paths.memory_file.write_text(json.dumps({
        "child_name": "Mila", "age": "5", "interests": ["dinosauri"],
        "facts": ["ima mačku"], "last_story": "Priča o zmaju",
    }, ensure_ascii=False), encoding="utf-8")
    store = ProfileStore(paths)
    items = store.list_profiles()
    assert len(items) == 1
    p = items[0]
    assert p["id"] == DEFAULT_PROFILE_ID
    assert p["name"] == "Mila" and p["child_name"] == "Mila"
    assert p["age"] == "5"
    assert p["interests"] == ["dinosauri"]
    assert p["facts"] == ["ima mačku"]
    mem = store.memory()
    assert mem["child_name"] == "Mila" and mem["last_story"] == "Priča o zmaju"
    # legacy fajl je migriran i uklonjen (nema duplirane kopije)
    assert not paths.memory_file.exists()
    assert json.loads(paths.profiles_file.read_text(encoding="utf-8"))["active_id"] == DEFAULT_PROFILE_ID


def test_store_create_limit_and_validation(tmp_path):
    paths = _paths(tmp_path)
    store = ProfileStore(paths)
    # Core: samo 1 profil
    with pytest.raises(ProfileError) as exc:
        store.create("Luka", "7", pro=False)
    assert exc.value.code == 402
    assert len(store.list_profiles()) == 1
    # prazno ime / predugacko
    with pytest.raises(ProfileError) as exc2:
        store.create("   ", "", pro=True)
    assert exc2.value.code == 400
    with pytest.raises(ProfileError):
        store.create("x" * 41, "", pro=True)
    with pytest.raises(ProfileError):
        store.create("Ana", "y" * 21, pro=True)
    # Pro: ukupno do 4
    a = store.create("Luka", "7", pro=True)
    b = store.create("Ana", "", pro=True)
    c = store.create("Sara", "9", pro=True)
    assert len(store.list_profiles()) == PRO_PROFILE_LIMIT
    assert a["name"] == "Luka" and a["child_name"] == "Luka" and a["age"] == "7"
    with pytest.raises(ProfileError) as exc3:
        store.create("Peti", "", pro=True)
    assert exc3.value.code == 402
    # Core limit konstanta
    assert FREE_PROFILE_LIMIT == 1


def test_store_update_select_delete_persist(tmp_path):
    paths = _paths(tmp_path)
    store = ProfileStore(paths)
    a = store.create("Luka", "7", pro=True)
    b = store.create("Ana", "4", pro=True)
    assert store.active_id() == DEFAULT_PROFILE_ID
    store.select(a["id"])
    assert store.active_id() == a["id"]
    with pytest.raises(ProfileError) as exc:
        store.select("nema")
    assert exc.value.code == 404
    upd = store.update(a["id"], name="Luka P.", age="8")
    assert upd["name"] == "Luka P." and upd["child_name"] == "Luka P." and upd["age"] == "8"
    assert store.update(a["id"], age="9")["name"] == "Luka P."
    with pytest.raises(ProfileError) as exc2:
        store.update("nema", name="X")
    assert exc2.value.code == 404
    # reload sa diska
    store2 = ProfileStore(paths)
    assert store2.active_id() == a["id"]
    assert {p["name"] for p in store2.list_profiles()} == {"Child 1", "Luka P.", "Ana"}
    # brisanje aktivnog prebacuje na prvi preostali
    store2.delete(a["id"])
    assert store2.active_id() != a["id"]
    assert store2.get(a["id"]) is None
    # poslednji profil se ne moze obrisati
    for pid in [p["id"] for p in store2.list_profiles()][:-1]:
        store2.delete(pid)
    last = store2.list_profiles()[0]["id"]
    with pytest.raises(ProfileError) as exc3:
        store2.delete(last)
    assert exc3.value.code == 400
    with pytest.raises(ProfileError):
        store2.delete("nema")


def test_store_memory_per_profile_and_default_name_update(tmp_path):
    paths = _paths(tmp_path)
    store = ProfileStore(paths)
    store.set_memory({"child_name": "Mila", "age": "5", "interests": ["dinosauri"], "facts": ["mačka"]})
    p = store.active_profile()
    assert p["name"] == "Mila" and p["child_name"] == "Mila"
    assert store.memory()["interests"] == ["dinosauri"]
    b = store.create("Luka", "7", pro=True)
    store.select(b["id"])
    store.set_memory({"child_name": "Luka", "interests": ["fudbal"]}, b["id"])
    assert store.memory()["child_name"] == "Luka"
    assert store.memory()["interests"] == ["fudbal"]
    assert store.memory()["facts"] == []
    store.select(DEFAULT_PROFILE_ID)
    assert store.memory()["child_name"] == "Mila"
    assert store.memory()["interests"] == ["dinosauri"]


# ---------------------------------------------------------------------------
# Engine: memorija, sistemski prompt i istorija po aktivnom profilu
# ---------------------------------------------------------------------------
def test_engine_prompt_and_history_follow_active_profile(tmp_path):
    paths = _paths(tmp_path)
    eng = _engine(tmp_path, paths)
    store = eng.profiles
    store.set_memory({"child_name": "Mila", "age": "5", "interests": ["dinosauri"]})
    luka = store.create("Luka", "7", pro=True)
    store.set_memory({"child_name": "Luka", "interests": ["fudbal"]}, luka["id"])

    assert "Mila" in eng.system_prompt() and "Luka" not in eng.system_prompt()
    eng.log_turn("ćao", "zdravo Mila")
    store.select(luka["id"])
    assert "Luka" in eng.system_prompt() and "Mila" not in eng.system_prompt()
    eng.log_turn("zdravo", "zdravo Luka")

    assert [r["user"] for r in eng.recent_questions(10)] == ["zdravo"]
    store.select(DEFAULT_PROFILE_ID)
    assert [r["user"] for r in eng.recent_questions(10)] == ["ćao"]
    # zapis u jsonl ima profile id
    lines = [json.loads(x) for x in paths.conversations_log.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert {rec["profile"] for rec in lines} == {DEFAULT_PROFILE_ID, luka["id"]}
    # brisanje istorije jednog profila ne dira drugi
    eng.purge_profile_history(luka["id"])
    lines2 = [json.loads(x) for x in paths.conversations_log.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert [rec["profile"] for rec in lines2] == [DEFAULT_PROFILE_ID]
    assert [r["user"] for r in eng.recent_questions(10)] == ["ćao"]


def test_engine_save_memory_uses_store(tmp_path, monkeypatch):
    paths = _paths(tmp_path)
    eng = _engine(tmp_path, paths)
    eng.save_memory({"child_name": "Mila", "age": "5"})
    assert eng.load_memory()["child_name"] == "Mila"
    # stari memory.json se ne pravi ponovo
    assert not paths.memory_file.exists()


# ---------------------------------------------------------------------------
# API: gating (Core 1 / Pro 4), CRUD, companion, migracija
# ---------------------------------------------------------------------------
@pytest.fixture()
def runtime(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.parental.bedtime_start = ""
    rt.config.parental.bedtime_end = ""
    rt.config.save(paths)
    return rt


def _pro(runtime, value):
    runtime.license.is_pro = lambda: value  # type: ignore[method-assign]


def test_api_profiles_core_limit_and_pro_limit(runtime):
    app = create_app(runtime)
    with TestClient(app) as client:
        r = client.get("/api/parental/profiles")
        assert r.status_code == 200
        p = r.json()
        assert p["pro"] is False and p["limit"] == 1 and p["active_id"] == DEFAULT_PROFILE_ID
        assert len(p["items"]) == 1
        assert set(p["items"][0]) == {"id", "name", "age", "created_at"}

        # Core: drugi profil -> 402 + jasna poruka, nista se ne menja
        r = client.post("/api/parental/profiles", json={"name": "Luka", "age": "7"})
        assert r.status_code == 402
        assert "Pro" in r.json()["detail"]
        assert len(client.get("/api/parental/profiles").json()["items"]) == 1

        # Pro: dozvoljeno do 4 ukupno
        _pro(runtime, True)
        ids = [p["active_id"]]
        for name in ("Luka", "Ana", "Sara"):
            r = client.post("/api/parental/profiles", json={"name": name, "age": ""})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["pro"] is True and body["limit"] == 4
            assert body["profile"]["name"] == name
            ids.append(body["profile"]["id"])
        assert len({x["id"] for x in client.get("/api/parental/profiles").json()["items"]}) == 4
        r = client.post("/api/parental/profiles", json={"name": "Peti"})
        assert r.status_code == 402

        # validacija
        assert client.post("/api/parental/profiles", json={"name": "  "}).status_code == 400
        assert client.post("/api/parental/profiles/update", json={"id": "nema", "name": "X"}).status_code == 404
        assert client.post("/api/parental/profiles/select", json={"id": "nema"}).status_code == 404
        assert client.post("/api/parental/profiles/delete", json={"id": "nema"}).status_code == 404
        assert client.post("/api/parental/profiles", content="nije json", headers={"Content-Type": "application/json"}).status_code == 400

        # update + select
        luka = ids[1]
        r = client.post("/api/parental/profiles/update", json={"id": luka, "name": "Luka P.", "age": "8"})
        assert r.status_code == 200
        r = client.post("/api/parental/profiles/select", json={"id": luka})
        assert r.status_code == 200 and r.json()["active_id"] == luka
        assert runtime.engine.profiles.active_id() == luka

        # Pro istekne: postojeci profili ostaju i mogu da se biraju, ali novi se ne mogu dodati
        _pro(runtime, False)
        p = client.get("/api/parental/profiles").json()
        assert p["limit"] == 1 and p["pro"] is False and len(p["items"]) == 4
        r = client.post("/api/parental/profiles", json={"name": "Novi"})
        assert r.status_code == 402
        r = client.post("/api/parental/profiles/select", json={"id": DEFAULT_PROFILE_ID})
        assert r.status_code == 200

        # delete + purge istorije tog profila
        runtime.engine.log_turn("cao", "zdravo Mila", DEFAULT_PROFILE_ID)
        runtime.engine.log_turn("zdravo", "zdravo Luka", luka)
        r = client.post("/api/parental/profiles/delete", json={"id": luka})
        assert r.status_code == 200
        assert luka not in {x["id"] for x in r.json()["items"]}
        log_lines = [json.loads(x) for x in runtime.paths.conversations_log.read_text(encoding="utf-8").splitlines() if x.strip()]
        assert {rec.get("profile") for rec in log_lines} == {DEFAULT_PROFILE_ID}


def test_api_recent_history_follows_active_profile(runtime):
    app = create_app(runtime)
    _pro(runtime, True)
    with TestClient(app) as client:
        runtime.engine.log_turn("pitanje Mila", "odgovor Mila", DEFAULT_PROFILE_ID)
        r = client.post("/api/parental/profiles", json={"name": "Luka", "age": "7"})
        luka_id = r.json()["profile"]["id"]
        runtime.engine.log_turn("pitanje Luke", "odgovor Luke", luka_id)
        state = client.get("/api/parental/state").json()
        assert [x["user"] for x in state["recent"]] == ["pitanje Mila"]
        client.post("/api/parental/profiles/select", json={"id": luka_id})
        state = client.get("/api/parental/state").json()
        assert [x["user"] for x in state["recent"]] == ["pitanje Luke"]


def test_api_profiles_companion_token_and_lan(runtime):
    app = create_app(runtime)
    token = runtime.config.server.token
    with TestClient(app) as local:
        r = local.post("/api/parental/profiles", json={"name": "Luka"})
        assert r.status_code == 402  # Core limit
    with TestClient(app, client=("192.168.1.50", 54321)) as lan:
        assert lan.get("/api/parental/profiles").status_code == 403
        assert lan.get("/api/companion/profiles").status_code == 401
        h = {"Authorization": f"Bearer {token}"}
        r = lan.get("/api/companion/profiles", headers=h)
        assert r.status_code == 200 and r.json()["items"][0]["id"] == DEFAULT_PROFILE_ID
        r = lan.post("/api/companion/profiles/update", headers=h, json={"id": DEFAULT_PROFILE_ID, "name": "Mila", "age": "5"})
        assert r.status_code == 200
        assert r.json()["items"][0]["name"] == "Mila" and r.json()["items"][0]["age"] == "5"
        r = lan.post("/api/companion/profiles/select", headers=h, json={"id": DEFAULT_PROFILE_ID})
        assert r.status_code == 200
        r = lan.post("/api/companion/profiles", headers=h, json={"name": "Drugi"})
        assert r.status_code == 402


def test_profiles_migrate_legacy_memory_on_first_request(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.parental.bedtime_start = ""
    rt.config.parental.bedtime_end = ""
    rt.config.save(paths)
    # simuliraj stariju instalaciju: memory.json postoji, profiles.json ne
    paths.memory_file.write_text(json.dumps({"child_name": "Mila", "age": "5", "interests": ["dinosauri"]}), encoding="utf-8")
    app = create_app(rt)
    with TestClient(app) as client:
        p = client.get("/api/parental/profiles").json()
        assert p["items"][0]["name"] == "Mila"
        assert not paths.memory_file.exists()
        assert rt.engine.load_memory()["age"] == "5"
        assert "Mila" in rt.engine.system_prompt()
