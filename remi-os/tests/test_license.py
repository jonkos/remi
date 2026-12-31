"""Testovi za Pro licencu (Creem client license API) bez prave mreze."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

import remi_os.license as license_mod
from remi_os.app import create_app
from remi_os.cli import main as cli_main
from remi_os.license import LicenseError, LicenseManager, mask_key
from remi_os.paths import AppPaths
from remi_os.runtime import build_runtime


class FakeCreem:
    """Minimalni Creem client-license API za testove."""

    def __init__(self):
        self.requests: list[tuple[str, dict]] = []
        self.validate_mode = "active"  # active | disabled | expired | notfound
        self.product_id = "prod_test"
        self.inst_status = "active"

    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, code: int, obj: dict):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    payload = json.loads(self.rfile.read(n) or b"{}")
                except Exception:  # noqa: BLE001
                    payload = {}
                fake.requests.append((self.path, payload))
                key = str(payload.get("key") or "")
                if self.path == "/v1/client/licenses/activate":
                    if key == "BAD":
                        self._json(400, {"message": ["Activation limit reached"]})
                        return
                    product = "prod_other" if key == "OTHER" else fake.product_id
                    self._json(200, {
                        "id": "lk_test", "object": "license", "status": "active", "key": key,
                        "product_id": product, "activation": 1, "activation_limit": 3,
                        "instance": {
                            "id": "lki_1", "object": "license-instance", "status": "active",
                            "name": payload.get("instance_name", ""),
                        },
                    })
                    return
                if self.path == "/v1/client/licenses/validate":
                    if key == "NOPE" or fake.validate_mode == "notfound":
                        self._json(404, {"message": ["License not found"]})
                        return
                    status = {"active": "active", "disabled": "disabled", "expired": "expired"}.get(
                        fake.validate_mode, "active"
                    )
                    self._json(200, {
                        "id": "lk_test", "object": "license", "status": status, "key": key,
                        "product_id": fake.product_id, "activation": 1, "activation_limit": 3,
                        "instance": {
                            "id": "lki_1", "object": "license-instance",
                            "status": fake.inst_status,
                        },
                    })
                    return
                if self.path == "/v1/client/licenses/deactivate":
                    if key == "NOPE":
                        self._json(404, {"message": ["License not found"]})
                        return
                    self._json(200, {"id": "lk_test", "status": "inactive",
                                     "instance": {"id": "lki_1", "status": "deactivated"}})
                    return
                self._json(404, {"message": ["Not found"]})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        return self

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def creem(monkeypatch):
    fake = FakeCreem().start()
    monkeypatch.setenv("REMI_CREEM_API", fake.url)
    monkeypatch.setenv("REMI_CREEM_PRODUCT_ID", "prod_test")
    monkeypatch.setenv("REMI_LICENSE_INSTANCE_NAME", "test-device")
    try:
        yield fake
    finally:
        fake.close()


def _manager(tmp_path):
    paths = AppPaths(tmp_path / "RemiOS")
    paths.ensure()
    return LicenseManager(paths), paths


def test_status_without_key(tmp_path):
    mgr, _paths = _manager(tmp_path)
    st = mgr.status()
    assert st["pro"] is False
    assert st["state"] == "none"
    assert st["key_masked"] == ""
    assert mgr.is_pro() is False


def test_activate_and_status_active(tmp_path, creem):
    mgr, paths = _manager(tmp_path)
    st = mgr.activate("KEY-1234-5678-9012", "my-laptop")
    assert st["pro"] is True
    assert st["state"] == "active"
    assert st["key_masked"] == "KEY-...9012"
    assert st["instance_name"] == "my-laptop"
    assert st["product_id"] == "prod_test"
    assert st["offline"] is False
    assert mgr.is_pro() is True
    saved = json.loads(paths.license_file.read_text(encoding="utf-8"))
    assert saved["key"] == "KEY-1234-5678-9012"
    assert saved["instance_id"] == "lki_1"
    path, payload = creem.requests[-1]
    assert path == "/v1/client/licenses/activate"
    assert payload == {"key": "KEY-1234-5678-9012", "instance_name": "my-laptop"}
    # mask helper
    assert mask_key("short") == "*****"
    assert mask_key("") == ""


def test_activate_errors(tmp_path, creem):
    mgr, _paths = _manager(tmp_path)
    with pytest.raises(LicenseError) as exc:
        mgr.activate("BAD")
    assert "Activation limit reached" in str(exc.value)
    assert exc.value.code == 400
    assert mgr.status()["state"] == "none"

    with pytest.raises(LicenseError) as exc2:
        mgr.activate("OTHER")
    assert "not for the Remi OS Pro product" in str(exc2.value)
    assert mgr.status()["state"] == "none"

    with pytest.raises(LicenseError) as exc3:
        mgr.activate("   ")
    assert "Enter a license key." in str(exc3.value)


def test_license_messages_follow_language(tmp_path, creem):
    from remi_os.i18n import reset_language, set_language

    mgr, _paths = _manager(tmp_path)
    token = set_language("sr")
    try:
        assert "licencnog kljuca" in mgr.status()["message"]
        with pytest.raises(LicenseError) as exc:
            mgr.activate("OTHER")
        assert "nije za Remi OS Pro" in str(exc.value)
    finally:
        reset_language(token)
    assert "No license key" in mgr.status()["message"]


def test_validate_active_disabled_and_notfound(tmp_path, creem):
    mgr, _paths = _manager(tmp_path)
    mgr.activate("KEY-AAAA-BBBB-CCCC")
    st = mgr.validate()
    assert st["pro"] is True and st["state"] == "active"
    path, payload = creem.requests[-1]
    assert path == "/v1/client/licenses/validate"
    assert payload == {"key": "KEY-AAAA-BBBB-CCCC", "instance_id": "lki_1"}

    creem.validate_mode = "disabled"
    st = mgr.validate()
    assert st["pro"] is False
    assert st["state"] == "invalid"
    assert "disabled" in st["message"]

    # vrati na aktivno pa 404 (nepostojeci kljuc)
    creem.validate_mode = "active"
    assert mgr.validate()["pro"] is True
    creem.validate_mode = "notfound"
    st = mgr.validate()
    assert st["pro"] is False
    assert "not found" in st["message"].lower() or "prepoznaje" in st["message"].lower()


def test_validate_wrong_device_status_invalid(tmp_path, creem):
    mgr, _paths = _manager(tmp_path)
    mgr.activate("KEY-AAAA-BBBB-CCCC")
    creem.inst_status = "deactivated"
    st = mgr.validate()
    assert st["pro"] is False
    assert "uredjaj=deactivated" in st["message"] or "deactivated" in st["message"]


def test_network_failure_keeps_grace_then_expires(tmp_path, creem, monkeypatch):
    mgr, _paths = _manager(tmp_path)
    mgr.activate("KEY-AAAA-BBBB-CCCC")
    # preusmeri na port gde nema servera -> mrezna greska
    monkeypatch.setenv("REMI_CREEM_API", "http://127.0.0.1:9")
    st = mgr.validate()
    assert st["pro"] is True
    assert st["state"] == "active"
    assert st["offline"] is True
    # istek grace perioda (simuliraj pomeranje vremena)
    saved = mgr.load()
    monkeypatch.setattr(license_mod, "_now", lambda: float(saved["last_valid_until"]) + 10)
    st2 = mgr.status()
    assert st2["pro"] is False
    assert st2["state"] == "expired_offline"


def test_deactivate_clears_state(tmp_path, creem):
    mgr, paths = _manager(tmp_path)
    mgr.activate("KEY-AAAA-BBBB-CCCC")
    st = mgr.deactivate()
    assert st["pro"] is False and st["state"] == "none"
    path, payload = creem.requests[-1]
    assert path == "/v1/client/licenses/deactivate"
    assert payload == {"key": "KEY-AAAA-BBBB-CCCC", "instance_id": "lki_1"}
    assert not paths.license_file.exists()


def test_api_endpoints_and_loopback_guard(tmp_path, creem):
    paths = AppPaths(tmp_path / "RemiOS")
    rt = build_runtime(paths)
    rt.config.tts.engine = "none"
    rt.config.save(paths)
    app = create_app(rt)
    with TestClient(app) as client:
        st = client.get("/api/license").json()
        assert st["state"] == "none"
        r = client.post("/api/license/activate", json={"key": ""})
        assert r.status_code == 400
        r = client.post("/api/license/activate", json={"key": "BAD"})
        assert r.status_code == 400
        assert "Activation limit" in r.json()["detail"]
        r = client.post("/api/license/activate", json={"key": "KEY-1111-2222-3333"})
        assert r.status_code == 200
        assert r.json()["pro"] is True
        assert client.get("/api/license").json()["pro"] is True
        r = client.post("/api/license/validate")
        assert r.status_code == 200 and r.json()["pro"] is True
        # sa LAN-a nema pristupa (middleware /api/ loopback)
        with TestClient(app, client=("192.168.1.50", 54321)) as lan:
            assert lan.get("/api/license").status_code == 403
            assert lan.post("/api/license/activate", json={"key": "x"}).status_code == 403
        r = client.post("/api/license/deactivate")
        assert r.status_code == 200 and r.json()["state"] == "none"


def test_cli_license_status_and_activate(tmp_path, creem, monkeypatch, capsys):
    monkeypatch.setenv("REMI_OS_HOME", str(tmp_path / "RemiOS"))
    assert cli_main(["license", "status"]) == 0
    assert "CORE:" in capsys.readouterr().out
    assert cli_main(["license", "activate", "KEY-9999-8888-7777", "--name", "cli-device"]) == 0
    out = capsys.readouterr().out
    assert "PRO:" in out and "cli-device" in out
    assert cli_main(["license", "activate", "BAD"]) == 1
    assert "Greska" in capsys.readouterr().err
    assert cli_main(["license", "deactivate"]) == 0
    assert "CORE:" in capsys.readouterr().out
