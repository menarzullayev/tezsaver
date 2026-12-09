"""Fluent (.ftl) matnlari: har bir til uchun bitta bundle.

Manba: `app/shared/i18n/locales/<til>.ftl`. Fluent id'lari nuqta qabul qilmaydi, shuning uchun
`start.greeting` id'si `start-greeting` ko'rinishida saqlanadi (kalitda `-` bo'lmagani uchun
qaytarish aniq).

fluent.runtime 0.4.0 2500 belgidan uzun argumentni `{???}` deb chiqaradi; limit shu modul
yuklanganda ko'tariladi (0008.11c).
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from fluent.runtime import FluentBundle, FluentResource, resolver
from fluent.runtime.resolver import Message
from fluent.syntax import FluentParser, FluentSerializer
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
    source = (LOCALES_DIR / language / "bot.ftl").read_text(encoding="utf-8")
    result = FluentBundle([language], use_isolating=False)
    result.add_resource(FluentResource(source))
    return result


def message_ids(language: str) -> list[str]:
    """Tildagi kalitlar (nuqta ko'rinishida), tartib bilan."""
    source = (LOCALES_DIR / language / "bot.ftl").read_text(encoding="utf-8")
    resource = FluentParser().parse(source)
    return sorted(
        dotted_key(entry.id.name)
        for entry in resource.body
        if isinstance(entry, fluent_ast.Message)
    )


_VARIABLE = re.compile(r"\$([a-z_]+)")


def find_message(language: str, key: str) -> Message | None:
    """Xabar yoki None (kalit yo'q bo'lsa). fluent.runtime `get_message` KeyError beradi."""
    mid = fluent_id(key)
    current = bundle(language)
    return current.get_message(mid) if current.has_message(mid) else None


@cache
def _variable_names(language: str) -> dict[str, tuple[str, ...]]:
    """Har xabarning o'zgaruvchilari (`$name`), kalit bo'yicha."""
    source = (LOCALES_DIR / language / "bot.ftl").read_text(encoding="utf-8")
    serializer = FluentSerializer()
    names: dict[str, tuple[str, ...]] = {}
    for entry in FluentParser().parse(source).body:
        if isinstance(entry, fluent_ast.Message):
            found = sorted(set(_VARIABLE.findall(serializer.serialize_entry(entry))))
            names[entry.id.name] = tuple(found)
    return names


def raw_text(language: str, key: str) -> str | None:
    """Shablon matni, o'zgaruvchilar o'rniga `{name}` bilan (eski JSON katalogdagi ko'rinish)."""
    message = find_message(language, key)
    if message is None or message.value is None:
        return None
    names = _variable_names(language).get(fluent_id(key), ())
    text, _errors = bundle(language).format_pattern(
        message.value, {name: "{" + name + "}" for name in names}
    )
    return str(text)
