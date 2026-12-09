"""Characterization: sof yordamchi funksiyalarning hozirgi xatti-harakati.

Bu testlar kodni o'zgartirishdan OLDIN yozilgan va eski kodda o'tadi.
Ular hozirgi natijani qulflaydi (shu jumladan g'alati holatlarni) —
L3 ko'chirish va tiplash natijani o'zgartirmasligini isbotlash uchun.
"""

from __future__ import annotations

import logging

import pytest

from app.modules.broadcast.infrastructure.pipeline.personalize import build_context, personalize
from app.modules.limits.infrastructure.service import LimitStatus
from app.modules.users.infrastructure.model import User
from app.modules.users.presentation.start_screen import _format_count, _join_blocks
from app.shared.config.logging_setup import level_number

pytestmark = pytest.mark.unit


def _user(**fields: object) -> User:
    base: dict[str, object] = {"tg_id": 1}
    base.update(fields)
    return User(**base)


class TestBuildContext:
    def test_defaults_when_user_has_no_name_or_username(self) -> None:
        ctx = build_context(_user())

        assert ctx.name == "do'st"
        assert ctx.username == ""
        assert ctx.language == "uz"
        assert ctx.remaining == "∞"

    def test_username_gets_at_prefix_and_full_name_wins_over_username(self) -> None:
        ctx = build_context(_user(full_name="Ali", username="ali_1", language="ru"))

        assert ctx.name == "Ali"
        assert ctx.username == "@ali_1"
        assert ctx.language == "ru"

    def test_username_is_used_as_name_when_full_name_missing(self) -> None:
        assert build_context(_user(username="ali_1")).name == "ali_1"

    def test_unlimited_daily_limit_gives_infinity(self) -> None:
        status = LimitStatus(
            is_pro=True, daily_used=3, daily_limit=0, concurrent_used=0, concurrent_limit=1
        )

        assert build_context(_user(), status).remaining == "∞"

    def test_remaining_comes_from_limit_status(self) -> None:
        status = LimitStatus(
            is_pro=False, daily_used=2, daily_limit=5, concurrent_used=0, concurrent_limit=1
        )

        assert build_context(_user(), status).remaining == str(status.daily_remaining)


class TestPersonalize:
    def test_known_tokens_are_replaced(self) -> None:
        ctx = build_context(_user(full_name="Ali", username="ali", language="ru"))

        text = personalize("Salom {name} {username} {language}", ctx)

        assert text == "Salom Ali @ali ru"

    def test_unknown_braces_are_left_untouched(self) -> None:
        ctx = build_context(_user())

        assert personalize("{other} {NAME} {name}", ctx) == "{other} {NAME} do'st"

    def test_repeated_tokens_are_all_replaced(self) -> None:
        ctx = build_context(_user(full_name="Ali"))

        assert personalize("{name}{name}", ctx) == "AliAli"

    def test_empty_username_produces_empty_token(self) -> None:
        ctx = build_context(_user(full_name="Ali"))

        assert personalize("[{username}]", ctx) == "[]"


class TestFormatCount:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (0, "0"),
            (999, "999"),
            (1_000, "1K"),
            (1_500, "1.5K"),
            (2_000, "2K"),
            (999_999, "1000K"),  # g'alati, lekin hozirgi xatti-harakat
            (1_000_000, "1M"),
            (1_999_999, "2M"),
        ],
    )
    def test_short_form(self, value: int, expected: str) -> None:
        assert _format_count(value) == expected


class TestJoinBlocks:
    def test_skips_empty_and_blank_blocks_and_strips_each(self) -> None:
        assert _join_blocks("a", "", "   ", " b ", "c") == "a\nb\nc"

    def test_no_blocks_gives_empty_string(self) -> None:
        assert _join_blocks() == ""
        assert _join_blocks("", " ") == ""


class TestLevelNumber:
    @pytest.mark.parametrize(
        ("name", "number"),
        [("info", logging.INFO), ("DEBUG", logging.DEBUG), ("trace", 5), ("success", 25)],
    )
    def test_known_names(self, name: str, number: int) -> None:
        assert level_number(name) == number

    def test_unknown_name_raises(self) -> None:
        with pytest.raises(ValueError, match="unknown log level: nope"):
            level_number("nope")
