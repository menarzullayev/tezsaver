"""Instagram karusel oqimi.

Raqobatchilarning hech biri karuseldan faqat birinchi elementni oladi. Bu yerda
barcha elementlar `media_group` sifatida yuboriladi va har biri alohida
keshlanadi.
"""

from __future__ import annotations

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.download.infrastructure.url_parser import parse
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 980_010
POST = "https://www.instagram.com/p/CarouselABC/"


async def _prefer(container: Container, tg_id: int) -> None:
    await container.users.get_or_create(tg_id)
    await container.users.set_quality(tg_id, "720p")


async def _cache_carousel(container: Container, count: int) -> None:
    """Karuselni keshga yozadi (har element alohida)."""
    parsed = parse(POST)
    for index in range(count):
        await container.cache.store(
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality="720p",
            item_index=index,
            file_id=f"CAROUSEL-{index}",
            media_type="photo" if index % 2 else "video",
            title="Albom",
        )


class TestCarouselFromCache:
    async def test_all_items_sent_as_media_group(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _prefer(container, USER)
        await _cache_carousel(container, 3)

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))

        groups = [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        assert groups, "media_group yuborilmadi"
        # Bitta media_group so'rovi, ichida 3 element.
        import json

        media = json.loads(groups[-1].payload["media"])
        assert len(media) == 3

    async def test_single_item_is_not_a_group(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Bitta elementli media guruh emas — oddiy video."""
        await _prefer(container, USER)
        await _cache_carousel(container, 1)

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))

        assert not [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        assert [m for m in telegram_state.sent if m.method == "sendVideo"]

    @pytest.mark.parametrize(("count", "sizes"), [(11, [6, 5]), (15, [8, 7]), (20, [10, 10])])
    async def test_large_carousel_is_split_into_balanced_groups(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
        count: int,
        sizes: list[int],
    ) -> None:
        """Telegram guruhda 2-10 ta qabul qiladi; 20 talik karusel to'liq ketsin.

        Ilgari `[:10]` bilan kesilardi. Oddiy bo'lish 11 ni [10, 1] qilardi —
        bitta elementli guruhni Telegram rad etadi.
        """
        import json

        await _prefer(container, USER)
        await _cache_carousel(container, count)

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))

        groups = [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        got = [len(json.loads(g.payload["media"])) for g in groups]
        assert got == sizes
        captions = [
            any(item.get("caption") for item in json.loads(g.payload["media"])) for g in groups
        ]
        assert captions == [True] + [False] * (len(groups) - 1), "caption takrorlandi"

    async def test_caption_on_first_item_only(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        import json

        await _prefer(container, USER)
        await _cache_carousel(container, 3)

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))
        groups = [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        media = json.loads(groups[-1].payload["media"])
        captions = [m.get("caption") for m in media if m.get("caption")]
        assert len(captions) == 1

    async def test_photos_and_videos_both_present(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        import json

        await _prefer(container, USER)
        await _cache_carousel(container, 4)

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))
        groups = [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        media = json.loads(groups[-1].payload["media"])
        types = {m.get("type") for m in media}
        assert "video" in types
        assert "photo" in types


class TestInstagramCaption:
    """Post matni to'liq, yig'iladigan iqtibos ichida — "Video by ..." emas."""

    @staticmethod
    async def _cache_post(container: Container, count: int, media_type: str) -> None:
        parsed = parse(POST)
        for index in range(count):
            await container.cache.store(
                platform=parsed.platform,
                media_id=parsed.media_id,
                quality="720p",
                item_index=index,
                file_id=f"POST-{index}",
                media_type=media_type,
                title="Post by ragsanajamalova",
                uploader="Ragsana Jamalova | Healthcare Manager",
                uploader_id="69904327913",
                description="A day in zoo park with family\n\n#zoopark #animal",
                like_count=71,
                comment_count=4,
                authors=("ragsanajamalova",),
            )

    async def test_album_caption_is_the_post_text(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        import json

        await _prefer(container, USER)
        await self._cache_post(container, 3, "photo")

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))
        groups = [m for m in telegram_state.sent if m.method == "sendMediaGroup"]
        caption = json.loads(groups[-1].payload["media"])[0]["caption"]
        assert caption.startswith(
            "<blockquote expandable>A day in zoo park with family\n\n#zoopark #animal</blockquote>"
        )
        assert "71" in caption and "@ragsanajamalova" in caption
        assert "Post by" not in caption
        assert "Healthcare Manager" not in caption

    async def test_single_video_caption_is_the_post_text(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _prefer(container, USER)
        await self._cache_post(container, 1, "video")

        await dispatcher.feed_update(bot, make_message(POST, tg_id=USER))
        [sent] = [m for m in telegram_state.sent if m.method == "sendVideo"]
        caption = str(sent.payload["caption"])
        assert caption.startswith("<blockquote expandable>A day in zoo park")
        assert "@ragsanajamalova" in caption
        assert "Post by" not in caption
