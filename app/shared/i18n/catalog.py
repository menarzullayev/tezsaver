"""Tarjima katalogi: matnlar Fluent (.ftl) fayllarida, `locales/<til>.ftl`.

Matnlar endi Fluent manbasida (`app/shared/i18n/locales/`). `CATALOG` shu manbaning
ko'rinishi: `CATALOG[til][kalit]` oddiy matnni (argumentsiz) beradi, `in`, `get` va
iteratsiya ham ishlaydi. Shablon argumentlari bilan render `Translator.get` orqali bo'ladi.

Tillar ro'yxati shu yerda: yangi til qo'shish uchun `locales/<til>.ftl` va bu tuple.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Final

from app.shared.i18n.fluent_bundles import bundle, dotted_key, fluent_id, message_ids

#: Til tartibi `LANGUAGE_CHOICES` uchun muhim (uz birinchi).
LANGUAGES: Final[tuple[str, ...]] = ("uz", "ru", "en", "tg")
FALLBACK_LANGUAGE: Final[str] = "uz"


class _Texts(Mapping[str, str]):
    """Bitta tilning matnlari: argumentsiz render."""

    def __init__(self, language: str) -> None:
        self._language = language

    def __getitem__(self, key: str) -> str:
        message = bundle(self._language).get_message(fluent_id(key))
        if message is None or message.value is None:
            raise KeyError(key)
        text, _errors = bundle(self._language).format_pattern(message.value, {})
        return str(text)

    def __iter__(self) -> Iterator[str]:
        return iter(message_ids(self._language))

    def __len__(self) -> int:
        return len(message_ids(self._language))


CATALOG: Final[dict[str, Mapping[str, str]]] = {
    language: _Texts(language) for language in LANGUAGES
}

__all__ = ["CATALOG", "FALLBACK_LANGUAGE", "LANGUAGES", "dotted_key"]
