"""Telegram'ga ketadigan HTML buzilmasligi kerak.

Bitta yopilmagan teg BUTUN xabarni yo'q qiladi: Telegram uni `Bad Request:
can't parse entities` bilan rad etadi va foydalanuvchi hech narsa olmaydi.
2026-09-10 da jonli jurnalda aynan shunday yozuv topildi
(`Unmatched end tag ... expected "</b>", found "</a>"`), lekin uni
takrorlab bo'lmadi — shundan keyin butun sinf test bilan yopildi.
"""

from __future__ import annotations

import html
import re

import pytest

from app.shared.i18n.catalog import CATALOG

pytestmark = pytest.mark.unit

#: Katalogda haqiqatan ishlatiladigan va jonli Telegram qabul qilgan teglar.
#: Yangi teg qo'shilsa test ataylab yiqiladi: uni avval haqiqiy bot bilan
#: sinash kerak, chunki Telegram HTML'ning faqat kichik qismini biladi va
#: noma'lum tegni butun xabar bilan birga rad etadi.
ALLOWED_TAGS = frozenset({"a", "b", "blockquote", "code"})

_TAG = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)[^>]*>")


def _imbalance(text: str) -> list[str]:
    """Yopilmagan yoki noto'g'ri yopilgan teglar ro'yxati."""
    stack: list[str] = []
    problems: list[str] = []
    for match in _TAG.finditer(text):
        closing, name = match.group(1), match.group(2).lower()
        if not closing:
            stack.append(name)
        elif not stack:
            problems.append(f"ortiqcha </{name}> (belgi {match.start()})")
        elif stack[-1] != name:
            problems.append(f"</{name}> kutilgani </{stack[-1]}> (belgi {match.start()})")
        else:
            stack.pop()
    problems += [f"yopilmagan <{name}>" for name in stack]
    return problems


def _markup_keys() -> list[tuple[str, str, str]]:
    return [
        (lang, key, value)
        for lang, block in CATALOG.items()
        for key, value in block.items()
        if isinstance(value, str) and "<" in value
    ]


class TestCatalogMarkup:
    def test_every_string_has_balanced_tags(self) -> None:
        broken = {
            f"{lang}/{key}": problems
            for lang, key, value in _markup_keys()
            if (problems := _imbalance(value))
        }
        assert not broken, f"buzilgan HTML: {broken}"

    def test_only_verified_tags_are_used(self) -> None:
        unknown = {
            f"{lang}/{key}": name
            for lang, key, value in _markup_keys()
            for name in {m.group(2).lower() for m in _TAG.finditer(value)}
            if name not in ALLOWED_TAGS
        }
        assert not unknown, f"Telegram bilmaydigan teg bo'lishi mumkin: {unknown}"

    def test_every_language_marks_up_the_same_keys(self) -> None:
        """Bir tilda `<b>` bo'lgan kalit boshqasida oddiy matn bo'lib qolmasin.

        Bunday farq tarjima paytida teg tushib qolganini bildiradi —
        ya'ni o'sha tilda xabar boshqacha ko'rinadi.
        """
        by_key: dict[str, set[str]] = {}
        for lang, key, _ in _markup_keys():
            by_key.setdefault(key, set()).add(lang)
        partial = {
            key: sorted(langs) for key, langs in by_key.items() if len(langs) != len(CATALOG)
        }
        assert not partial, f"faqat ba'zi tillarda HTML: {partial}"


class TestEscaping:
    """Ishonchsiz qiymat HTML'ni buza olmasligi kerak."""

    @pytest.mark.parametrize(
        "hostile",
        [
            'https://x.uz/"><b>buzuq',
            "https://x.uz/?a=1&b=2",
            "<script>alert(1)</script>",
            "kanal </a> nomi",
        ],
    )
    def test_escaped_value_cannot_break_a_link(self, hostile: str) -> None:
        rendered = CATALOG["uz"]["help.privacy"].format(url=html.escape(hostile, quote=True))
        assert not _imbalance(rendered), rendered
