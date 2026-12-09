"""Broadcast trigger va rejalashtirish sweep."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import structlog
from aiogram import Bot
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.broadcast.infrastructure.model import BroadcastTrigger, CampaignStatus, TriggerKind
from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
from app.modules.broadcast.infrastructure.pipeline.engine import BroadcastEngine
from app.modules.users.infrastructure.model import Subscription, SubscriptionStatus, User

logger = structlog.get_logger(__name__)


async def process_scheduled(
    engine: BroadcastEngine, bot: Bot, campaigns: BroadcastCampaignService
) -> int:
    """Vaqt kelgan rejalashtirilgan kampaniyalarni ishga tushiradi."""
    due = await campaigns.due_scheduled()
    for campaign in due:
        logger.info("scheduled_campaign_starting", campaign_id=campaign.id)
        await engine.run_campaign(bot, campaign.id)
    return len(due)


async def process_recurring(
    engine: BroadcastEngine, bot: Bot, campaigns: BroadcastCampaignService
) -> int:
    """Takroriy kampaniyalarni qayta ishga tushiradi."""
    due = await campaigns.due_recurring()
    count = 0
    for campaign in due:
        await engine.run_campaign(bot, campaign.id)
        next_at = campaigns.next_recurring_at(campaign.recurring, datetime.now(UTC))
        await campaigns.update_recurring_next(campaign.id, next_at, CampaignStatus.SCHEDULED)
        count += 1
    return count


async def process_api_queue(
    engine: BroadcastEngine, bot: Bot, campaigns: BroadcastCampaignService, redis: Redis
) -> int:
    """Redis API navbatidagi kampaniyalarni ishga tushiradi."""
    count = 0
    while True:
        campaign_id = await campaigns.pop_api_queue(redis)
        if campaign_id is None:
            break
        await engine.run_campaign(bot, campaign_id)
        count += 1
    return count


async def process_triggers(
    session_factory: async_sessionmaker[AsyncSession],
    engine: BroadcastEngine,
    bot: Bot,
    campaigns: BroadcastCampaignService,
) -> int:
    """Drip/trigger qoidalarini bajaradi."""
    triggers = await campaigns.list_triggers()
    fired = 0
    now = datetime.now(UTC)

    for trigger in triggers:
        if not trigger.enabled or not trigger.content_text:
            continue
        tg_ids = await _match_trigger(session_factory, trigger, now)
        if not tg_ids:
            continue
        campaign = await campaigns.create(
            created_by_tg_id=0,
            content_text=trigger.content_text,
            name=f"trigger:{trigger.kind}",
        )
        async with session_factory() as session:
            row = await session.get(BroadcastTrigger, trigger.id)
            if row:
                row.last_run_at = now
                await session.commit()
        await engine.run_campaign(bot, campaign.id)
        fired += 1
    return fired


async def _match_trigger(
    session_factory: async_sessionmaker[AsyncSession],
    trigger: BroadcastTrigger,
    now: datetime,
) -> list[int]:
    async with session_factory() as session:
        if trigger.kind == TriggerKind.INACTIVE_DAYS:
            cutoff = now - timedelta(days=trigger.threshold)
            stmt = select(User.tg_id).where(
                User.is_blocked.is_(False),
                User.ads_opt_out.is_(False),
                (User.last_seen_at.is_(None) | (User.last_seen_at < cutoff)),
            )
            return [int(r) for r in (await session.execute(stmt)).scalars()]
        if trigger.kind == TriggerKind.PRO_EXPIRING_DAYS:
            horizon = now + timedelta(days=trigger.threshold)
            stmt = (
                select(User.tg_id)
                .join(Subscription)
                .where(
                    Subscription.status == SubscriptionStatus.ACTIVE,
                    Subscription.expires_at <= horizon,
                    Subscription.expires_at > now,
                )
            )
            return [int(r) for r in (await session.execute(stmt)).scalars()]
    return []
