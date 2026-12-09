"""Reklama va e'lonlarni tarqatish — professional kampaniya API.

Eski `BroadcastService` nomi saqlangan; ichida `BroadcastEngine` ishlaydi.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from aiogram import Bot
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.broadcast.infrastructure.model import BroadcastCampaign
from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
from app.modules.broadcast.infrastructure.pipeline.engine import (
    FREE_MESSAGES_PER_SECOND,
    BroadcastEngine,
    BroadcastResult,
)
from app.modules.broadcast.infrastructure.pipeline.segment import Segment
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService

__all__ = ["FREE_MESSAGES_PER_SECOND", "BroadcastResult", "BroadcastService", "Segment"]


class BroadcastService:
    """Reklama xabarlarini tarqatadi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        redis: Redis,
        limits: LimitService | None = None,
    ) -> None:
        self._campaigns = BroadcastCampaignService(session_factory, settings)
        limits = limits or LimitService(redis, settings)
        self._engine = BroadcastEngine(session_factory, settings, redis, limits, self._campaigns)
        self.campaigns = self._campaigns

    async def audience(
        self, *, include_pro: bool = False, segment: Segment | None = None
    ) -> list[tuple[int, int]]:
        return await self._engine.audience(segment=segment, include_pro=include_pro)

    async def audience_size(
        self, *, include_pro: bool = False, segment: Segment | None = None
    ) -> int:
        return await self._engine.audience_size(segment=segment, include_pro=include_pro)

    async def send(
        self,
        bot: Bot,
        *,
        text: str,
        include_pro: bool = False,
        respect_daily_cap: bool = True,
        segment: Segment | None = None,
        admin_tg_id: int | None = None,
    ) -> BroadcastResult:
        return await self._engine.send(
            bot,
            text=text,
            include_pro=include_pro,
            respect_daily_cap=respect_daily_cap,
            segment=segment,
            admin_tg_id=admin_tg_id,
        )

    async def run_campaign(self, bot: Bot, campaign_id: int) -> BroadcastResult:
        return await self._engine.run_campaign(bot, campaign_id)

    async def send_test(
        self, bot: Bot, *, admin_tg_id: int, text: str, copy_from: tuple[int, int] | None = None
    ) -> bool:
        return await self._engine.send_test(
            bot, admin_tg_id=admin_tg_id, text=text, copy_from=copy_from
        )

    async def pause(self, campaign_id: int) -> None:
        await self._engine.pause(campaign_id)

    async def resume(self, campaign_id: int) -> None:
        await self._engine.resume(campaign_id)

    async def cancel(self, campaign_id: int) -> None:
        await self._engine.cancel(campaign_id)

    async def get_state(self, campaign_id: int) -> str:
        return await self._engine.get_state(campaign_id)

    async def create_scheduled(
        self,
        *,
        admin_tg_id: int,
        text: str,
        scheduled_at: datetime,
        segment: Segment | None = None,
    ) -> BroadcastCampaign:
        return await self._campaigns.create(
            created_by_tg_id=admin_tg_id,
            content_text=text,
            segment=segment,
            scheduled_at=scheduled_at,
        )

    async def opt_out(self, tg_id: int) -> bool:
        return await self._campaigns.opt_out(tg_id)

    async def export_csv(self, campaign_id: int, path: Path) -> int:
        return await self._campaigns.export_csv(campaign_id, path)

    async def analytics(self, campaign_id: int) -> dict[str, Any]:
        return await self._campaigns.analytics_summary(campaign_id)
