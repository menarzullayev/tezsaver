"""Reklama tarqatish: auditoriya, chegaralar va xatoliklar."""

from __future__ import annotations

import time
from contextlib import aclosing

import pytest
from aiogram import Bot
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import QueuePool

from app.infrastructure.container import Container
from app.modules.broadcast.infrastructure.broadcast_service import BroadcastService
from app.modules.broadcast.infrastructure.pipeline.segment import Segment
from app.modules.settings.domain.registry import REGISTRY
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.modules.users.infrastructure.service import UserService
from tests.support.factories import create_user, grant_pro
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


async def _users(service: UserService, count: int, *, start: int = 20_000) -> list[int]:
    """Bir nechta foydalanuvchi yaratadi va ularning `tg_id` larini qaytaradi."""
    ids = []
    for index in range(count):
        user = await service.get_or_create(start + index)
        ids.append(user.tg_id)
    return ids


class TestAudience:
    async def test_includes_regular_users(
        self, broadcast_service: BroadcastService, user_service: UserService
    ) -> None:
        await _users(user_service, 3)
        assert len(await broadcast_service.audience()) == 3

    async def test_excludes_pro_users(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """PRO — reklamasiz. Bu ular to'layotgan narsaning bir qismi."""
        await _users(user_service, 3)
        pro_user = await user_service.by_tg_id(20_000)
        assert pro_user is not None
        await grant_pro(session_factory, user_id=pro_user.id)

        audience = await broadcast_service.audience()
        assert len(audience) == 2
        assert 20_000 not in {tg_id for _, tg_id in audience}

    async def test_can_include_pro_for_announcements(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Xizmat e'lonlari hammaga yetishi kerak."""
        await _users(user_service, 2)
        user = await user_service.by_tg_id(20_000)
        assert user is not None
        await grant_pro(session_factory, user_id=user.id)

        assert len(await broadcast_service.audience(include_pro=True)) == 2

    async def test_excludes_blocked_users(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await _users(user_service, 2)
        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == 20_000))).scalar_one()
            user.is_blocked = True
            await session.commit()

        assert len(await broadcast_service.audience()) == 1


class TestSending:
    async def test_message_reaches_every_user(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await _users(user_service, 3)
        result = await broadcast_service.send(bot, text="Yangilik!")

        assert result.sent == 3
        assert result.total == 3
        assert result.delivery_rate == 1.0
        assert len([m for m in telegram_state.sent if m.method == "sendMessage"]) == 3

    async def test_disabled_ads_send_nothing(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await settings_service.set("ads.enabled", False)
        await _users(user_service, 3)

        result = await broadcast_service.send(bot, text="Yangilik!")
        assert result.total == 0
        assert not telegram_state.sent

    async def test_blocked_user_is_marked_and_skipped_next_time(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Bloklagan foydalanuvchiga qayta urinish behuda trafik."""
        await _users(user_service, 3)
        telegram_state.block_bot(20_001)

        first = await broadcast_service.send(bot, text="Birinchi")
        assert first.blocked == 1
        assert first.sent == 2

        second = await broadcast_service.send(bot, text="Ikkinchi")
        assert second.total == 2, "bloklagan foydalanuvchi auditoriyada qoldi"

    async def test_failure_is_counted_not_raised(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Bitta xatolik butun tarqatishni to'xtatmasligi kerak."""
        await _users(user_service, 3)
        telegram_state.fail_chat(20_001, 400, "Bad Request: chat not found")

        result = await broadcast_service.send(bot, text="Yangilik")
        assert result.failed == 1
        assert result.sent == 2
        assert result.errors


class TestDailyCap:
    async def test_cap_stops_further_ads(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        bot: Bot,
    ) -> None:
        await settings_service.set("ads.max_per_user_per_day", 2)
        await _users(user_service, 1)

        assert (await broadcast_service.send(bot, text="1")).sent == 1
        assert (await broadcast_service.send(bot, text="2")).sent == 1

        third = await broadcast_service.send(bot, text="3")
        assert third.sent == 0
        assert third.skipped_limit == 1

    async def test_zero_cap_means_unlimited(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        bot: Bot,
    ) -> None:
        await settings_service.set("ads.max_per_user_per_day", 0)
        await _users(user_service, 1)
        for _ in range(5):
            assert (await broadcast_service.send(bot, text="x")).sent == 1

    async def test_cap_can_be_bypassed_for_announcements(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        bot: Bot,
    ) -> None:
        await settings_service.set("ads.max_per_user_per_day", 1)
        await _users(user_service, 1)
        await broadcast_service.send(bot, text="reklama")

        urgent = await broadcast_service.send(bot, text="e'lon", respect_daily_cap=False)
        assert urgent.sent == 1

    async def test_cap_is_per_user(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        bot: Bot,
    ) -> None:
        await settings_service.set("ads.max_per_user_per_day", 1)
        await _users(user_service, 2)
        assert (await broadcast_service.send(bot, text="1")).sent == 2
        assert (await broadcast_service.send(bot, text="2")).skipped_limit == 2


@pytest.mark.slow
class TestRateLimiting:
    async def test_sending_is_throttled(
        self, broadcast_service: BroadcastService, user_service: UserService, bot: Bot
    ) -> None:
        """Telegram soniyasiga ~30 xabarga ruxsat beradi; oshsa vaqtinchalik blok."""
        count = 30
        await _users(user_service, count)

        started = time.perf_counter()
        result = await broadcast_service.send(bot, text="tezlik sinovi")
        elapsed = time.perf_counter() - started

        assert result.sent == count
        rate = REGISTRY["ads.messages_per_second"].default
        minimum = count / rate * 0.8
        assert elapsed >= minimum, (
            f"{count} xabar {elapsed:.2f}s da ketdi — chegara hisobga olinmagan"
        )


class TestRichEmoji:
    """Tarqatish ham botning qolgan xabarlari kabi HTML + bezak oladi.

    Oldin `parse_mode` berilmas edi — middleware `<tg-emoji>` qo'sha olmasdi
    va animatsiyali ikonkalar oddiy emojiga tushib qolardi.
    """

    @pytest.fixture
    def rich(self, bot: Bot, settings_service: SettingsService) -> None:
        from app.shared.middlewares.rich_emoji import RichEmojiMiddleware

        bot.session.middleware(RichEmojiMiddleware(settings_service))

    async def test_broadcast_text_is_sent_as_html_with_decorations(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        bot: Bot,
        rich: None,
        telegram_state: TelegramState,
    ) -> None:
        tg_ids = await _users(user_service, 1)
        await broadcast_service.send(bot, text="📣 Yangilik!")

        sent = telegram_state.messages_to(tg_ids[0])[-1]
        assert sent.payload.get("parse_mode") == "HTML"
        assert "<tg-emoji" in str(sent.payload["text"])


class TestAudienceIsStreamed:
    """Auditoriya bo'lak-bo'lak o'qilishi kerak.

    Bir million foydalanuvchida to'liq ro'yxat 3 GB egallardi va uni
    SANASH uchun ham yuklanardi: reklama menyusi 33 soniya ochilardi,
    ya'ni umuman ochilmasdi (o'lchandi, `docs/10-operations/miqyos.md`).
    """

    async def test_every_recipient_appears_exactly_once(self, container: Container) -> None:
        """Tarqatish HAQIQATAN ishlatadigan yo'l sinaladi.

        Ilgari bu test `audience_batches` ni chaqirardi — u esa
        2026-09-10 dan keyin hech kim ishlatmaydigan funksiyaga aylandi,
        ya'ni test o'zidan boshqa hech narsani himoya qilmasdi.
        """
        from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
        from app.modules.broadcast.infrastructure.pipeline.segment import Segment, audience_count

        for i in range(7):
            await container.users.get_or_create(5_500_000 + i)
        campaigns = BroadcastCampaignService(container.session_factory, container.settings)
        campaign = await campaigns.create(created_by_tg_id=5_500_000, content_text="salom")

        async with container.session_factory() as session:
            total = await audience_count(session, Segment())

        seen: list[int] = []
        async for chunk in campaigns.audience_chunks(campaign, size=2):
            assert len(chunk) <= 2, "bo'lak hajmi buzildi"
            seen.extend(uid for uid, _, _ in chunk)

        assert len(seen) == total, (len(seen), total)
        assert len(set(seen)) == len(seen), "takrorlangan qabul qiluvchi"

    async def test_a_suspended_chunk_generator_holds_no_connection(
        self, container: Container, db_engine: AsyncEngine
    ) -> None:
        """Yarim yo'lda to'xtatilgan generator ulanishni ushlab qolmasin.

        Tarqatish sikli bekor qilish va pauzada `break` qiladi. Ilgari
        `audience_chunks` butun generator davomida ochiq sessiyani ushlab
        turardi, ya'ni `break` dan keyin u GC kelgunicha osilib qolardi.
        Ikki oqibati bor edi:

        * havzadan ulanish yo'qolardi (`DB_POOL_SIZE` = 10);
        * GC noto'g'ri kontekstda `greenlet_spawn` chaqirib, jarayonning
          async mashinasini buzardi — 2026-09-10 da bitta pytest
          ishchisidagi 508 ta test shu sababdan setup'da yiqildi.
        """
        from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService

        for i in range(5):
            await container.users.get_or_create(5_700_000 + i)
        campaigns = BroadcastCampaignService(container.session_factory, container.settings)
        campaign = await campaigns.create(created_by_tg_id=5_700_000, content_text="salom")

        # Fayl bazasida havza `AsyncAdaptedQueuePool` — band ulanishlarni
        # sanay oladi. `:memory:` dagi `StaticPool` unday emas, shuning
        # uchun tekshiruv aniq turga bog'lanadi.
        pool = db_engine.pool
        assert isinstance(pool, QueuePool), f"kutilmagan havza turi: {type(pool).__name__}"

        async with aclosing(campaigns.audience_chunks(campaign, size=1)) as stream:
            assert await anext(stream), "birinchi bo'lak bo'sh"
            # Generator SHU YERDA to'xtab turibdi — `break` dan keyingi holat.
            assert pool.checkedout() == 0, (
                f"osilgan generator {pool.checkedout()} ta ulanishni ushlab turibdi"
            )

    async def test_the_count_matches_the_list(self, container: Container) -> None:
        """Sanash va o'qish bir xil segmentni ko'rishi kerak."""
        from app.modules.broadcast.infrastructure.pipeline.segment import (
            Segment,
            audience_count,
            audience_query,
        )

        await container.users.get_or_create(5_600_001)
        async with container.session_factory() as session:
            assert await audience_count(session, Segment()) == len(
                await audience_query(session, Segment())
            )


class TestAudienceCountCache:
    """Auditoriya soni keshlanadi.

    `platforma` filtri bilan sanoq 30M yuklashda 10.8 soniya oladi
    (`docs/10-operations/miqyos.md`), admin esa segmentni tanlaguncha
    ekranni bir necha marta ochadi — ya'ni o'sha 10.8 soniya har
    bosishda takrorlanardi.
    """

    async def test_the_second_call_comes_from_redis(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
        redis_client: Redis,
    ) -> None:
        await settings_service.set("ads.audience_count_ttl_seconds", 300)
        await create_user(session_factory, tg_id=880_001)
        first = await broadcast_service.audience_size()
        assert first == 1

        # Yangi foydalanuvchi qo'shildi, lekin son keshda — o'zgarmasligi
        # kerak. Aynan shu kesh ishlayotganining isboti.
        await create_user(session_factory, tg_id=880_002)
        assert await broadcast_service.audience_size() == 1

    async def test_a_zero_ttl_turns_the_cache_off(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Aniq son kerak bo'lganda kesh butunlay o'chiriladi."""
        await settings_service.set("ads.audience_count_ttl_seconds", 0)
        await create_user(session_factory, tg_id=880_011)
        assert await broadcast_service.audience_size() == 1

        await create_user(session_factory, tg_id=880_012)
        assert await broadcast_service.audience_size() == 2

    async def test_each_segment_gets_its_own_entry(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Bitta segmentning soni boshqasiga qaytarilmasligi kerak."""
        await settings_service.set("ads.audience_count_ttl_seconds", 300)
        await create_user(session_factory, tg_id=880_021, language="uz")
        await create_user(session_factory, tg_id=880_022, language="ru")

        assert await broadcast_service.audience_size(segment=Segment(language="uz")) == 1
        assert await broadcast_service.audience_size(segment=Segment(language="ru")) == 1
        assert await broadcast_service.audience_size() == 2

    async def test_pro_and_free_are_counted_separately(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """`include_pro` kalitning bir qismi — aks holda birinchi javob ikkalasiga ketardi."""
        await settings_service.set("ads.audience_count_ttl_seconds", 300)
        await create_user(session_factory, tg_id=880_031)

        free = await broadcast_service.audience_size(include_pro=False)
        with_pro = await broadcast_service.audience_size(include_pro=True)

        assert free == 1
        assert with_pro >= free
