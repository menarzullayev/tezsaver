"""Yayin matnidagi `{name}` o'rniga qo'yiladigan ism HTML'da ekranlanadi (parse_mode=HTML)."""

from __future__ import annotations

import pytest

from app.modules.broadcast.infrastructure.pipeline.personalize import build_context, personalize
from app.modules.users.infrastructure.model import User

pytestmark = pytest.mark.unit


def _user(full_name: str, username: str | None) -> User:
    return User(tg_id=1, language="uz", full_name=full_name, username=username)


def test_hostile_full_name_is_escaped_in_broadcast_text() -> None:
    ctx = build_context(_user("<3 Ali & Co", None))
    text = personalize("Salom, {name}!", ctx)
    assert text == "Salom, &lt;3 Ali &amp; Co!"


def test_plain_full_name_is_unchanged() -> None:
    ctx = build_context(_user("Ali Valiyev", None))
    assert personalize("Salom, {name}!", ctx) == "Salom, Ali Valiyev!"
