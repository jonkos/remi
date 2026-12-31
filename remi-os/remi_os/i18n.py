"""Mali i18n sloj za Remi OS (UI jezik: en/sr).

Jezik se bira po zahtevu: ``?lang=`` > ``X-Remi-Lang`` header > ``config.language``
(podrazumevano ``en``). Kontekst se cuva u contextvar-u, pa svaki request (i
async task koji nasledi kontekst) vidi jezik tog zahteva.

Poruke u backendu se pisu kao ``tr("srpski", "english")``: izvorni srpski ostaje
u kodu, a engleski se vraca kada je izabran jezik ``en``. Van request-a (npr. u
pozadinskim thread-ovima, CLI-ju i testovima bez konteksta) vazi podrazumevani
jezik ``en``.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Optional

DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = ("en", "sr")

_language: ContextVar[str] = ContextVar("remi_language", default=DEFAULT_LANGUAGE)


def normalize_language(value: object) -> Optional[str]:
    """Vrati ``en``/``sr`` za prepoznatu vrednost; ``None`` za praznu/nepoznatu."""
    if value is None:
        return None
    text = str(value).strip().lower().replace("_", "-")
    if not text:
        return None
    if text == "en" or text.startswith("en-"):
        return "en"
    if text == "sr" or text.startswith("sr-"):
        return "sr"
    return None


def current_language() -> str:
    """Jezik tekuceg konteksta (``en`` ili ``sr``)."""
    return _language.get()


def set_language(value: object) -> Token:
    """Postavi jezik konteksta; vrati token za ``reset_language``."""
    lang = normalize_language(value) or DEFAULT_LANGUAGE
    return _language.set(lang)


def reset_language(token: Token) -> None:
    _language.reset(token)


def tr(sr: str, en: str) -> str:
    """Izaberi srpski ili engleski tekst za tekuci jezik."""
    return sr if _language.get() == "sr" else en
