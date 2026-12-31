"""Testovi za mDNS oglašavanje (remi_os/discovery.py)."""

from __future__ import annotations

import socket

import pytest

from remi_os import discovery


def test_local_addresses_returns_strings():
    addrs = discovery.local_ipv4_addresses()
    assert all(isinstance(a, str) and a.count(".") == 3 for a in addrs)
    assert "127.0.0.1" not in addrs


def test_build_service_info(monkeypatch):
    pytest.importorskip("zeroconf")
    monkeypatch.setattr(discovery, "local_ipv4_addresses", lambda: ["192.168.1.50"])
    info = discovery.build_service_info(8770, version="9.9.9")
    assert info.port == 8770
    assert info.server == "remi.local."
    assert info.type == "_remi._tcp.local."
    props = {k.decode(): v.decode() for k, v in info.properties.items()}
    assert props == {"path": "/ws", "api": "/v1", "version": "9.9.9"}
    assert [socket.inet_ntoa(a) for a in info.addresses] == ["192.168.1.50"]


def test_build_service_info_without_address(monkeypatch):
    pytest.importorskip("zeroconf")
    monkeypatch.setattr(discovery, "local_ipv4_addresses", lambda: [])
    with pytest.raises(RuntimeError):
        discovery.build_service_info(8770)


def test_advertiser_disabled():
    adv = discovery.Advertiser(8770, enabled=False)
    assert adv.start() is False
    assert adv.active is False
    adv.stop()  # ne sme da pukne


def test_advertiser_start_stop(monkeypatch):
    pytest.importorskip("zeroconf")
    monkeypatch.setattr(discovery, "local_ipv4_addresses", lambda: ["192.168.1.50"])
    adv = discovery.Advertiser(8771)
    try:
        started = adv.start()
    except Exception as exc:  # mreža u CI može da zabrani multicast
        pytest.skip(f"mDNS nije dostupan u okruzenju: {exc}")
    assert started is True
    assert adv.active is True
    adv.stop()
    assert adv.active is False
