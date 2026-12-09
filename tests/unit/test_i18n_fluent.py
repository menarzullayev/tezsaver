"""Fluent matnlari: golden parity, argument limiti, fayl sog'lomligi va tillar tengligi.

`tests/fixtures/i18n_golden.json` — JSON katalogdan (Fluent'gacha) render qilingan matnlarning
sha256 digest'lari, har kalit x til x argument namunasi uchun. Shu sababli `uz` baytma-bayt bir
xil, `ru`/`en`/`tg` esa o'zgarmagan.
"""

from __future__ import annotations

import hashlib
import json
import re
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
# Generator (tests/fixtures/make_i18n_golden.py) bilan bir xil namunalar.
SAMPLES: dict[str, str] = {
    "plain": "Ali",
    "empty": "",
    "html": "<b>&\"'</b>",
    "long": "ab" * 3000,
    "number": "1234567",
}


def _translator() -> Translator:
    # get() sozlamalarga murojaat qilmaydi; resolve() bu testda ishlatilmaydi.
    return Translator(cast(Any, None))


def _variables(message_id: str, language: str) -> list[str]:
    source = (LOCALES_DIR / f"{language}.ftl").read_text(encoding="utf-8")
    resource = FluentParser().parse(source)
    serializer = FluentSerializer()
    for entry in resource.body:
        if isinstance(entry, fluent_ast.Message) and entry.id.name == message_id:
            return sorted(set(re.findall(r"\$([a-z_]+)", serializer.serialize_entry(entry))))
    return []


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
    resource = FluentParser().parse((LOCALES_DIR / f"{language}.ftl").read_text(encoding="utf-8"))
    junk = [entry for entry in resource.body if isinstance(entry, fluent_ast.Junk)]
    assert junk == []


def test_every_language_has_the_same_keys() -> None:
    reference = message_ids("uz")
    for language in LANGUAGES:
        assert message_ids(language) == reference, language


def test_missing_key_falls_back_then_returns_the_key() -> None:
    translator = _translator()
    assert translator.get("no.such.key", "tg") == "no.such.key"
