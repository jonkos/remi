"""Testovi za CLI (verzija, selftest)."""

from __future__ import annotations

from remi_os import __version__, cli


def test_version(capsys):
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == __version__
    assert cli.main(["version"]) == 0
    assert capsys.readouterr().out.strip() == __version__


def test_tee_skips_none_streams():
    import io

    out = io.StringIO()
    tee = cli._Tee(out, None)
    assert tee.write("zdravo") == 6
    tee.flush()
    assert out.getvalue() == "zdravo"
    assert tee.isatty() is False


def test_selftest_core_ok(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REMI_OS_HOME", str(tmp_path / "RemiOS"))
    monkeypatch.setenv("REMI_OS_MDNS", "0")
    rc = cli.main(["selftest"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "[OK] UI fajlovi" in out
    assert "[OK] persona" in out
    assert "[OK] qrcode" in out
    assert "Rezultat: OK" in out
