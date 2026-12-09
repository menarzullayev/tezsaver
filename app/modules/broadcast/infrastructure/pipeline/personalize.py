"""Matn shaxsiylashtirish tokenlari."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from app.modules.limits.infrastructure.service import LimitStatus
from app.modules.users.infrastructure.model import User

_TOKEN = re.compile(r"\{(name|remaining|language|username)\}")


@dataclass(slots=True)
class PersonalizeContext:
    """Bitta foydalanuvchi uchun token qiymatlari."""

    name: str
    remaining: str
    language: str
    username: str


def build_context(user: User, limits: LimitStatus | None = None) -> PersonalizeContext:
    remaining = "∞"
    if limits is not None and limits.daily_remaining is not None:
        remaining = str(limits.daily_remaining)
    return PersonalizeContext(
        name=html.escape(user.full_name or user.username or "do'st", quote=False),
        remaining=remaining,
        language=user.language or "uz",
        username=f"@{user.username}" if user.username else "",
    )


def personalize(text: str, ctx: PersonalizeContext) -> str:
    """`{name}`, `{remaining}`, `{language}`, `{username}` almashtirish."""

    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        return getattr(ctx, key, match.group(0))

    return _TOKEN.sub(repl, text)
