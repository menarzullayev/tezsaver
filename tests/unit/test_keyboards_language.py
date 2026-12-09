"""Til klaviaturasi — hozir uchta til, ertaga yuzta.

Bu fayl bitta savolga javob beradi: yangi til qo'shish klaviatura kodiga
tegishni talab qiladimi? Talab qilmasligi kerak.
"""

from __future__ import annotations

import pytest

from app.shared.i18n.translator import BoundTranslator, Translator
from app.shared.presentation.keyboards import (
    LANGUAGE_COLUMNS,
    LANGUAGE_PAGE_SIZE,
    language_keyboard,
)

pytestmark = pytest.mark.unit


class _StubTranslator(Translator):
    """Faqat matn qaytaradi — klaviatura testiga sozlama kerak emas."""

    def __init__(self) -> None:
        pass

    def get(self, key: str, language: str, /, **params: object) -> str:
        return key


def _t() -> BoundTranslator:
    return BoundTranslator(_StubTranslator(), "uz")


def _codes(count: int) -> list[str]:
    return [f"l{index}" for index in range(count)]


class TestLanguageKeyboardScales:
    def test_three_languages_fit_one_row(self) -> None:
        codes = _codes(3)
        markup = language_keyboard(codes, {c: c for c in codes}, _t())

        assert len(markup.inline_keyboard) == 1
        assert len(markup.inline_keyboard[0]) == 3

    def test_a_full_page_needs_no_navigation(self) -> None:
        codes = _codes(LANGUAGE_PAGE_SIZE)
        markup = language_keyboard(codes, {c: c for c in codes}, _t())

        buttons = [b for row in markup.inline_keyboard for b in row]
        assert len(buttons) == LANGUAGE_PAGE_SIZE
        assert all(b.callback_data is not None for b in buttons)
        assert not any((b.callback_data or "").startswith("lang_page:") for b in buttons)

    def test_a_hundred_languages_paginate_instead_of_scrolling(self) -> None:
        """Yuz tilni bitta klaviaturaga qo'ysak, foydalanuvchi aylantirib charchaydi."""
        codes = _codes(100)
        markup = language_keyboard(codes, {c: c for c in codes}, _t())

        buttons = [b for row in markup.inline_keyboard for b in row]
        languages = [b for b in buttons if (b.callback_data or "").startswith("lang:")]
        navigation = [b for b in buttons if (b.callback_data or "").startswith("lang_page:")]

        assert len(languages) == LANGUAGE_PAGE_SIZE, "sahifa o'lchamidan oshib ketdi"
        assert len(navigation) == 1, "birinchi sahifada faqat 'keyingi' bo'lishi kerak"

    def test_the_last_page_offers_only_a_way_back(self) -> None:
        codes = _codes(100)
        last = (100 + LANGUAGE_PAGE_SIZE - 1) // LANGUAGE_PAGE_SIZE - 1
        markup = language_keyboard(codes, {c: c for c in codes}, _t(), page=last)

        navigation = [
            b
            for row in markup.inline_keyboard
            for b in row
            if (b.callback_data or "").startswith("lang_page:")
        ]
        assert len(navigation) == 1
        assert navigation[0].callback_data == f"lang_page:{last - 1}"

    def test_a_page_beyond_the_end_clamps(self) -> None:
        """Eski xabardagi tugma bosilsa ham klaviatura buzilmasligi kerak."""
        codes = _codes(5)
        markup = language_keyboard(codes, {c: c for c in codes}, _t(), page=99)

        buttons = [b for row in markup.inline_keyboard for b in row]
        assert len(buttons) == 5

    def test_rows_never_grow_wider_than_the_column_limit(self) -> None:
        codes = _codes(40)
        markup = language_keyboard(codes, {c: c for c in codes}, _t())

        for row in markup.inline_keyboard:
            assert len(row) <= LANGUAGE_COLUMNS
