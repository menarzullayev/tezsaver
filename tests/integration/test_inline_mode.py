"""Inline rejim — istalgan chatda `@bot <havola>`.

Bot profilida inline yoqilgan edi, lekin handler yo'q edi: foydalanuvchi
javobsiz aylanani ko'rardi. Telegram inline javobga 15 soniya beradi, ya'ni
yuklash mumkin emas — faqat keshdagi fayl beriladi.
"""

from __future__ import annotations

import json
from typing import cast

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_inline_query

pytestmark = pytest.mark.integration

LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
USER = 9_100_001


def _answers(state: TelegramState) -> list[dict[str, object]]:
    return [m.payload for m in state.sent if m.method == "answerInlineQuery"]


def _results(payload: dict[str, object]) -> list[dict[str, object]]:
    raw = payload.get("results") or "[]"
    return json.loads(raw) if isinstance(raw, str) else cast("list[dict[str, object]]", raw)


class TestInlineFromCache:
    async def test_cached_video_is_offered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="youtube",
            media_id="dQw4w9WgXcQ",
            quality="720p",
            file_id="CACHED_VIDEO",
            title="Sinov",
        )

        await dispatcher.feed_update(bot, make_inline_query(LINK, tg_id=USER))

        answers = _answers(telegram_state)
        assert answers, "inline so'roviga javob berilmadi"
        results = _results(answers[0])
        assert results, "keshdagi fayl taklif qilinmadi"
        assert results[0]["video_file_id"] == "CACHED_VIDEO"

    async def test_uncached_link_sends_the_user_to_the_bot(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """15 soniyada yuklab bo'lmaydi — botga yo'naltiramiz."""
        await dispatcher.feed_update(
            bot, make_inline_query("https://youtu.be/notcachedxx", tg_id=USER + 1)
        )

        answers = _answers(telegram_state)
        assert answers
        assert not _results(answers[0])
        assert answers[0].get("button"), "botga o'tkazuvchi tugma yo'q"

    async def test_paid_copies_are_never_offered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Pulga olingan nusxa inline orqali bepul tarqalmasligi kerak."""
        await container.cache.store(
            platform="youtube",
            media_id="soldone",
            quality="1080p",
            file_id="PAID",
            is_paid=True,
        )

        await dispatcher.feed_update(
            bot, make_inline_query("https://youtu.be/soldonexxx", tg_id=USER + 2)
        )

        assert not _results(_answers(telegram_state)[0])

    @pytest.mark.parametrize("query", ["", "salom", "not a link at all"])
    async def test_useless_queries_still_answer(
        self, query: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Javobsiz qolgan inline so'rov foydalanuvchida aylana bo'lib qotadi."""
        await dispatcher.feed_update(bot, make_inline_query(query, tg_id=USER + 3))
        assert _answers(telegram_state), f"javob berilmadi: {query!r}"

    async def test_link_inside_text_is_found(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="youtube", media_id="dQw4w9WgXcQ", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_inline_query(f"mana {LINK} ko'r", tg_id=USER + 4))
        assert _results(_answers(telegram_state)[0])
