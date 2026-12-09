"""Fluent (.ftl) matnlari: har bir til uchun bitta bundle.

Manba: `app/shared/i18n/locales/<til>.ftl`. Fluent id'lari nuqta qabul qilmaydi, shuning uchun
`start.greeting` id'si `start-greeting` ko'rinishida saqlanadi (kalitda `-` bo'lmagani uchun
qaytarish aniq).

fluent.runtime 0.4.0 2500 belgidan uzun argumentni `{???}` deb chiqaradi; limit shu modul
yuklanganda ko'tariladi (0008.11c).
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from fluent.runtime import FluentBundle, FluentResource, resolver
from fluent.syntax import FluentParser
from fluent.syntax import ast as fluent_ast

resolver.MAX_PART_LENGTH = 1_000_000

LOCALES_DIR = Path(__file__).with_name("locales")


def fluent_id(key: str) -> str:
    return key.replace(".", "-")


def dotted_key(message_id: str) -> str:
    return message_id.replace("-", ".")


@cache
def bundle(language: str) -> FluentBundle:
    """Tilning bundle'i. Fayl yo'q bo'lsa xato: til ro'yxati va fayllar mos kelishi kerak."""
    source = (LOCALES_DIR / f"{language}.ftl").read_text(encoding="utf-8")
    result = FluentBundle([language], use_isolating=False)
    result.add_resource(FluentResource(source))
    return result


def message_ids(language: str) -> list[str]:
    """Tildagi kalitlar (nuqta ko'rinishida), tartib bilan."""
    source = (LOCALES_DIR / f"{language}.ftl").read_text(encoding="utf-8")
    resource = FluentParser().parse(source)
    return sorted(
        dotted_key(entry.id.name)
        for entry in resource.body
        if isinstance(entry, fluent_ast.Message)
    )
