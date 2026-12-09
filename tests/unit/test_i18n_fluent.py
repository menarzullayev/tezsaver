"""Fluent matnlari: golden parity, argument limiti, fayl sog'lomligi va tillar tengligi.

`tests/fixtures/i18n_golden.json` — eski JSON katalog tarjimoni (bbff0a8) chiqargan matnlarning
sha256 digest'lari: har kalit x 4 til x 14 argument namunasi. Shu sababli hamma tillar baytma-bayt
bir xil bo'lishi shart (uz, ru, en, tg).
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from pathlib import Path
from typing import Any, cast

import pytest
from fluent.syntax import FluentParser, FluentSerializer
from fluent.syntax import ast as fluent_ast

from app.shared.i18n.catalog import LANGUAGES
from app.shared.i18n.fluent_bundles import LOCALES_DIR, message_ids
from app.shared.i18n.translator import Translator

pytestmark = pytest.mark.unit

GOLDEN = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "i18n_golden.json").read_text(encoding="utf-8")
)
# Namunalar: eski tarjimon bilan (bbff0a8) xuddi shu qiymatlar bilan olingan digest'lar.
SAMPLES: dict[str, Any] = {
    "plain": "Ali",
    "empty": "",
    "long": "ab" * 3000,
    "brace_open": "{",
    "brace_close": "}",
    "lt": "<",
    "amp": "&",
    "quotes": '"it\'s"',
    "newline": "line1\nline2",
    "lead_trail": "  spaced  ",
    "emoji": "👍🏽 🇺🇿 ✅",
    "int_big": 1000,
    "int_zero": 0,
    "none": None,
}


def _translator() -> Translator:
    # get() sozlamalarga murojaat qilmaydi; resolve() bu testda ishlatilmaydi.
    return Translator(cast(Any, None))


@cache
def _variable_index(language: str) -> dict[str, list[str]]:
    """Har xabarning o'zgaruvchilari: fayl bir marta parse qilinadi (testlar sekin bo'lmasin)."""
    source = (LOCALES_DIR / language / "bot.ftl").read_text(encoding="utf-8")
    serializer = FluentSerializer()
    index: dict[str, list[str]] = {}
    for entry in FluentParser().parse(source).body:
        if isinstance(entry, fluent_ast.Message):
            found = re.findall(r"\$([a-z_]+)", serializer.serialize_entry(entry))
            index[entry.id.name] = sorted(set(found))
    return index


def _variables(message_id: str, language: str) -> list[str]:
    return _variable_index(language).get(message_id, [])


def test_golden_parity_for_every_key_language_and_sample() -> None:
    translator = _translator()
    mismatches: list[str] = []
    for label, expected in GOLDEN.items():
        language, key, sample = label.split("|")
        message_id = key.replace(".", "-")
        names = _variables(message_id, language)
        params = {} if sample == "-" else dict.fromkeys(names, SAMPLES[sample])
        rendered = translator.get(key, language, **params)
        if hashlib.sha256(rendered.encode("utf-8")).hexdigest() != expected:
            mismatches.append(label)
    assert mismatches == [], f"{len(mismatches)} farq, masalan: {mismatches[:5]}"


def test_six_thousand_character_argument_renders_complete() -> None:
    value = "ab" * 3000  # 6000 belgi: fluent.runtime standart limiti (2500) dan katta
    text = _translator().get("start.status_bonus", "uz", bonus=value)
    assert value in text
    assert "{???}" not in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_ftl_files_parse_without_junk(language: str) -> None:
    resource = FluentParser().parse(
        (LOCALES_DIR / language / "bot.ftl").read_text(encoding="utf-8")
    )
    junk = [entry for entry in resource.body if isinstance(entry, fluent_ast.Junk)]
    assert junk == []


def test_every_language_has_the_same_keys() -> None:
    reference = message_ids("uz")
    for language in LANGUAGES:
        assert message_ids(language) == reference, language


def test_missing_key_falls_back_then_returns_the_key() -> None:
    translator = _translator()
    assert translator.get("no.such.key", "tg") == "no.such.key"
