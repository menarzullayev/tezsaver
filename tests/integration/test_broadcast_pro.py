"""Broadcast Pro — segment, opt-out, draft, analytics."""

from __future__ import annotations

from pathlib import Path

import pytest
from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.broadcast.infrastructure.broadcast_service import BroadcastService
from app.modules.broadcast.infrastructure.pipeline.segment import Segment
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.modules.users.infrastructure.service import UserService
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


async def _users(
    user_service: UserService,
    session_factory: async_sessionmaker[AsyncSession],
    count: int,
    *,
    start: int = 30_000,
    language: str | None = None,
) -> list[int]:
    ids = []
    for index in range(count):
        user = await user_service.get_or_create(start + index)
        if language:
            async with session_factory() as session:
                row = (
                    await session.execute(select(User).where(User.tg_id == start + index))
                ).scalar_one()
                row.language = language
                await session.commit()
        ids.append(user.tg_id)
    return ids


class TestSegmentation:
    async def test_language_filter(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await user_service.get_or_create(30_000)
        await user_service.get_or_create(30_001)
        async with session_factory() as session:
            uz = (await session.execute(select(User).where(User.tg_id == 30_000))).scalar_one()
            ru = (await session.execute(select(User).where(User.tg_id == 30_001))).scalar_one()
            uz.language = "uz"
            ru.language = "ru"
            await session.commit()
        seg = Segment(language="uz")
        audience = await broadcast_service.audience(segment=seg)
        assert len(audience) == 1
        assert audience[0][1] == 30_000

    async def test_opt_out_excluded(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await _users(user_service, session_factory, 2)
        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == 30_000))).scalar_one()
            user.ads_opt_out = True
            await session.commit()
        assert len(await broadcast_service.audience()) == 1


class TestOptOut:
    async def test_stop_ads(
        self, broadcast_service: BroadcastService, user_service: UserService
    ) -> None:
        await user_service.get_or_create(30_010)
        assert await broadcast_service.opt_out(30_010)
        user = await user_service.by_tg_id(30_010)
        assert user is not None and user.ads_opt_out


class TestWeeklyCap:
    async def test_weekly_cap_skips(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
        bot: Bot,
    ) -> None:
        await settings_service.set("ads.max_per_user_per_day", 0)
        await settings_service.set("ads.max_per_user_per_week", 1)
        await _users(user_service, session_factory, 1)
        assert (await broadcast_service.send(bot, text="1")).sent == 1
        second = await broadcast_service.send(bot, text="2")
        assert second.sent == 0
        assert second.skipped_weekly == 1


class TestDraftAndExport:
    async def test_draft_save_and_csv(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
        bot: Bot,
        tmp_path: Path,
    ) -> None:
        await _users(user_service, session_factory, 1)
        result = await broadcast_service.send(bot, text="Export test", admin_tg_id=1)
        assert result.campaign_id is not None
        path = tmp_path / "export.csv"
        written = await broadcast_service.export_csv(result.campaign_id, path)
        text = path.read_text()
        assert "tg_id" in text
        assert written == len(text.splitlines()) - 1, "sarlavhadan tashqari har qator sanalsin"

    async def test_draft_library(self, broadcast_service: BroadcastService) -> None:
        draft = await broadcast_service.campaigns.save_draft(
            name="welcome",
            content_text="Salom {name}!",
            segment=Segment(language="uz"),
            created_by_tg_id=1,
            is_template=True,
        )
        templates = await broadcast_service.campaigns.list_drafts(templates_only=True)
        assert any(d.id == draft.id for d in templates)


class TestPersonalization:
    async def test_name_token_in_message(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await user_service.get_or_create(30_020, full_name="Ali")
        await broadcast_service.send(bot, text="Salom {name}!", admin_tg_id=1)
        sent = telegram_state.messages_to(30_020)
        assert any("Ali" in str(m.payload.get("text", "")) for m in sent)


class TestCampaignControl:
    async def test_pause_and_cancel_state(
        self,
        broadcast_service: BroadcastService,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await _users(user_service, session_factory, 5)
        campaign = await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="Slow", segment=Segment()
        )
        await broadcast_service.pause(campaign.id)
        assert await broadcast_service.get_state(campaign.id) == "paused"
        await broadcast_service.cancel(campaign.id)
        assert await broadcast_service.get_state(campaign.id) == "cancelled"
