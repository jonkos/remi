"""Zajedničko za testove: mDNS off (da testovi ne ometaju lokalnu mrežu)."""

import os

os.environ.setdefault("REMI_OS_MDNS", "0")
