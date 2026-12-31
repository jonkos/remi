"""mDNS oglašavanje Remi OS-a: servis _remi._tcp.local. i host remi.local.

Roditelju/robotu omogućava da umesto IP adrese koristi "remi.local"
(Windows 10+, macOS, Linux; ESP32 može kasnije da proba i ovo ime).

Sve je best-effort: ako zeroconf nije instaliran ili mreža ne dopušta multicast,
server nastavlja normalno da radi (samo bez mDNS-a).
"""

from __future__ import annotations

import socket
from typing import Any

from . import __version__

SERVICE_TYPE = "_remi._tcp.local."
SERVICE_NAME = "Remi OS"
MDNS_HOST = "remi.local."


def local_ipv4_addresses() -> list[str]:
    """LAN IPv4 adrese ovog računara (bez loopback-a), best-effort."""
    addrs: set[str] = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                addrs.add(ip)
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                addrs.add(ip)
    except OSError:
        pass
    return sorted(addrs)


def build_service_info(
    port: int,
    name: str = SERVICE_NAME,
    host: str = MDNS_HOST,
    version: str | None = None,
) -> Any:
    """Napravi zeroconf ServiceInfo za Remi OS (baca RuntimeError ako nema adrese)."""
    from zeroconf import ServiceInfo

    addrs = local_ipv4_addresses()
    if not addrs:
        raise RuntimeError("Nema LAN IPv4 adrese za mDNS.")
    props = {"path": "/ws", "api": "/v1", "version": version or __version__}
    return ServiceInfo(
        SERVICE_TYPE,
        f"{name}.{SERVICE_TYPE}",
        addresses=[socket.inet_aton(a) for a in addrs],
        port=int(port),
        properties=props,
        server=host,
    )


class Advertiser:
    """Best-effort mDNS oglašavanje; nikad ne ruši server ako ne uspe."""

    def __init__(self, port: int, name: str = SERVICE_NAME, enabled: bool = True):
        self.port = int(port)
        self.name = name
        self.enabled = enabled
        self._zc = None
        self._info = None

    @property
    def active(self) -> bool:
        return self._zc is not None

    def start(self) -> bool:
        if not self.enabled or self._zc is not None:
            return self.active
        try:
            from zeroconf import Zeroconf

            info = build_service_info(self.port, self.name)
            zc = Zeroconf()
            try:
                zc.register_service(info)
            except Exception:
                zc.close()
                raise
            self._zc, self._info = zc, info
            return True
        except Exception:  # noqa: BLE001 - mDNS je opcion
            self.stop()
            return False

    def stop(self) -> None:
        zc, info = self._zc, self._info
        self._zc = None
        self._info = None
        try:
            if zc is not None and info is not None:
                zc.unregister_service(info)
        except Exception:  # noqa: BLE001
            pass
        try:
            if zc is not None:
                zc.close()
        except Exception:  # noqa: BLE001
            pass
