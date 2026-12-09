"""Kampaniya yuborish dvigateli — pause/resume, jurnal, A/B."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.broadcast.infrastructure.model import (
    BroadcastCampaign,
    BroadcastDelivery,
    CampaignStatus,
    ContentType,
    DeliveryStatus,
)
from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
from app.modules.broadcast.infrastructure.pipeline.personalize import build_context, personalize
from app.modules.broadcast.infrastructure.pipeline.segment import (
    Segment,
    audience_count,
    audience_query,
)
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.shared.core.db import session_scope

logger = structlog.get_logger(__name__)

_DAILY_ADS_KEY = "ads:sent:{user_id}:{day}"
_WEEKLY_ADS_KEY = "ads:sent_week:{user_id}:{week}"
_JOB_STATE = "broadcast:job:{id}:state"

#: Telegram'ning bepul chegarasi. `ads.messages_per_second` shundan
#: yuqori qo'yilsa `allow_paid_broadcast` ham yoqilgan bo'lishi shart,
#: aks holda Telegram 429 qaytaradi va botni bloklaydi.
FREE_MESSAGES_PER_SECOND = 30

#: Auditoriya sonining kesh kaliti. Segment JSON'i kalitning ichida:
#: kombinatsiyalar cheksiz, lekin admin bitta segmentni bir necha marta
#: ochadi va aynan shu takroriy ochish qimmat edi.
_AUDIENCE_KEY = "tz:audience:"


@dataclass(slots=True)
class BroadcastResult:
    """Tarqatish natijasi."""

    total: int = 0
    sent: int = 0
    skipped_pro: int = 0
    skipped_limit: int = 0
    skipped_weekly: int = 0
    skipped_quiet: int = 0
    skipped_optout: int = 0
    blocked: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)
    campaign_id: int | None = None

    @property
    def delivery_rate(self) -> float:
        return self.sent / self.total if self.total else 0.0


class BroadcastEngine:
    """Kampaniya va oddiy tarqatishni bajaradi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        redis: Redis,
        limits: LimitService,
        campaigns: BroadcastCampaignService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._redis = redis
        self._limits = limits
        self._campaigns = campaigns

    async def audience(
        self, *, segment: Segment | None = None, include_pro: bool = False
    ) -> list[tuple[int, int]]:
        """Butun auditoriyani ro'yxat sifatida qaytaradi — **faqat sinov uchun**.

        Ishlab chiqarish yo'llarida ishlatilmaydi: son kerak bo'lsa
        `audience_size()`, tarqatish uchun `audience_chunks()` bor.
        2M lik segmentda bu 152 s va 6 GB oladi (miqyos.md), ya'ni
        9.4M auditoriyada jarayonni o'ldiradi.
        """
        seg = segment or Segment()
        async with self._session_factory() as session:
            rows = await audience_query(session, seg, include_pro=include_pro)
        return [(uid, tg) for uid, tg, _ in rows]

    async def _delivery_rate(self) -> int:
        """Sekundiga nechta xabar yuboriladi.

        `ads.messages_per_second` sozlamadan olinadi, lekin Telegram'ning
        bepul chegarasidan yuqorisi `ads.allow_paid_broadcast` yoqilgan
        bo'lishini talab qiladi (har xabar 0.1 Stars, va bot balansida
        kamida 10 000 Stars bo'lishi shart). Yoqilmagan bo'lsa qiymat
        pasaytiriladi — aks holda Telegram 429 qaytarib botni butunlay
        bloklaydi.
        """
        rate = await self._settings.get_int("ads.messages_per_second")
        if rate <= FREE_MESSAGES_PER_SECOND:
            return rate
        if await self._settings.get_bool("ads.allow_paid_broadcast"):
            return rate
        logger.warning(
            "broadcast_rate_clamped_paid_disabled",
            configured_rate=rate,
            free_limit=FREE_MESSAGES_PER_SECOND,
            free_limit_2=FREE_MESSAGES_PER_SECOND,
        )
        return FREE_MESSAGES_PER_SECOND

    async def audience_size(
        self, *, segment: Segment | None = None, include_pro: bool = False
    ) -> int:
        """Auditoriya hajmi — bazada sanaladi, ro'yxat yuklanmasdan.

        Admin ekranlariga faqat shu son kerak edi, lekin ular
        `len(audience())` yozardi: butun auditoriya `User` obyektlari
        bilan xotiraga tortilardi. 2026-09-10 da o'lchandi (miqyos.md).

        Natija Redis'da `ads.audience_count_ttl_seconds` davomida
        saqlanadi. Sanoqning o'zi ham qimmat: `platforma` filtri bilan u
        30M yuklashda 10.8 soniya olardi, admin esa segmentni tanlaguncha
        ekranni bir necha marta ochadi. Son biroz eskirishi mumkin — u
        auditoriyani TANLASH uchun, yetkazishni hisoblash uchun emas
        (yetkazish `audience_chunks()` bilan jonli o'qiladi).
        """
        seg = segment or Segment()
        ttl = await self._settings.get_int("ads.audience_count_ttl_seconds")
        key = f"{_AUDIENCE_KEY}{'pro' if include_pro else 'free'}:{seg.to_json()}"

        if ttl > 0 and (cached := await self._redis.get(key)) is not None:
            return int(cached)

        async with self._session_factory() as session:
            total = await audience_count(session, seg, include_pro=include_pro)

        if ttl > 0:
            await self._redis.set(key, total, ex=ttl)
        return total

    async def send(
        self,
        bot: Bot,
        *,
        text: str,
        include_pro: bool = False,
        respect_daily_cap: bool = True,
        segment: Segment | None = None,
        admin_tg_id: int | None = None,
        is_test: bool = False,
    ) -> BroadcastResult:
        """Oddiy matn tarqatish (legacy API)."""
        if not await self._settings.get_bool("ads.enabled"):
            logger.info("ads_disabled_broadcast_cancelled")
            return BroadcastResult()

        campaign = await self._campaigns.create(
            created_by_tg_id=admin_tg_id or 0,
            content_text=text,
            segment=segment,
            include_pro=include_pro,
            is_test=is_test,
            skip_frequency_cap=not respect_daily_cap,
        )
        async with self._session_factory() as session:
            campaign.status = CampaignStatus.RUNNING
            await session.merge(campaign)
            await session.commit()

        return await self.run_campaign(bot, campaign.id)

    async def run_campaign(self, bot: Bot, campaign_id: int) -> BroadcastResult:
        """Kampaniyani to'liq bajaradi."""
        async with self._session_factory() as session:
            row = await session.get(BroadcastCampaign, campaign_id)
            if row is None:
                return BroadcastResult()
            row.status = CampaignStatus.RUNNING
            row.started_at = datetime.now(UTC)
            await session.commit()

        campaign = await self._campaigns.get(campaign_id)
        if campaign is None:
            return BroadcastResult()

        await self._set_state(campaign_id, "running")

        test_only: list[tuple[int, int, User]] | None = None
        if campaign.is_test and campaign.created_by_tg_id:
            async with self._session_factory() as session:
                admin = (
                    await session.execute(
                        select(User).where(User.tg_id == campaign.created_by_tg_id)
                    )
                ).scalar_one_or_none()
            if admin:
                test_only = [(admin.id, admin.tg_id, admin)]

        # Auditoriya bo'lak-bo'lak o'qiladi va hajm bazada sanaladi: bir
        # million foydalanuvchida to'liq ro'yxat 3 GB egallardi va uni
        # SANASH uchun ham yuklanardi (33 soniya, o'lchangan).
        async def recipients() -> AsyncIterator[tuple[int, int, User]]:
            if test_only is not None:
                for row in test_only:
                    yield row
                return
            async for chunk in self._campaigns.audience_chunks(campaign):
                for row in chunk:
                    yield row

        total = len(test_only) if test_only else await self._campaigns.audience_size(campaign)
        result = BroadcastResult(total=total, campaign_id=campaign_id)
        await self._update_totals(campaign_id, total=result.total)

        ab_phase = bool(campaign.variant_a_text and campaign.variant_b_text)
        sample_size = max(1, int(result.total * campaign.ab_sample_pct / 100)) if ab_phase else 0
        ab_counts: dict[str, int] = {"a": 0, "b": 0}
        ab_clicks: dict[str, int] = {"a": 0, "b": 0}
        interval = 1 / await self._delivery_rate()
        markup = self._load_markup(campaign)

        index = -1
        async for user_id, tg_id, user in recipients():
            index += 1
            state = await self._get_state(campaign_id)
            if state == "cancelled":
                break
            while state == "paused":
                await asyncio.sleep(1)
                state = await self._get_state(campaign_id)
                if state == "cancelled":
                    break

            if user.ads_opt_out:
                result.skipped_optout += 1
                await self._log_delivery(campaign_id, user_id, tg_id, DeliveryStatus.SKIPPED_OPTOUT)
                continue

            if not campaign.skip_frequency_cap:
                cap = await self._settings.get_int("ads.max_per_user_per_day")
                if cap and await self._sent_today(user_id) >= cap:
                    result.skipped_limit += 1
                    await self._log_delivery(
                        campaign_id, user_id, tg_id, DeliveryStatus.SKIPPED_LIMIT
                    )
                    continue
                weekly = await self._settings.get_int("ads.max_per_user_per_week")
                if weekly and await self._sent_week(user_id) >= weekly:
                    result.skipped_weekly += 1
                    await self._log_delivery(
                        campaign_id, user_id, tg_id, DeliveryStatus.SKIPPED_WEEKLY
                    )
                    continue

            if await self._campaigns.is_quiet_hour(user):
                result.skipped_quiet += 1
                await self._log_delivery(campaign_id, user_id, tg_id, DeliveryStatus.SKIPPED_QUIET)
                continue

            text, variant = self._resolve_content(campaign, index, sample_size, ab_phase, ab_counts)
            limits = await self._limits.status(user_id, is_pro=False)
            text = personalize(text, build_context(user, limits))

            delivered, msg_id = await self._deliver(
                bot,
                tg_id=tg_id,
                campaign=campaign,
                text=text,
                markup=markup,
                result=result,
            )
            if delivered:
                result.sent += 1
                if not campaign.skip_frequency_cap:
                    await self._record_sent(user_id)
                await self._log_delivery(
                    campaign_id,
                    user_id,
                    tg_id,
                    DeliveryStatus.SENT,
                    ab_variant=variant,
                    message_id=msg_id,
                )
            await self._update_totals(
                campaign_id,
                sent=result.sent,
                blocked=result.blocked,
                skipped_limit=result.skipped_limit,
                skipped_weekly=result.skipped_weekly,
                skipped_quiet=result.skipped_quiet,
                skipped_optout=result.skipped_optout,
                failed=result.failed,
            )
            await asyncio.sleep(interval)

        if ab_phase and not campaign.ab_winner and sample_size:
            winner = self._pick_ab_winner(ab_counts, ab_clicks)
            await self._set_ab_winner(campaign_id, winner)

        final_status = (
            CampaignStatus.CANCELLED
            if await self._get_state(campaign_id) == "cancelled"
            else CampaignStatus.COMPLETED
        )
        await self._finish_campaign(campaign_id, final_status, result)
        logger.info("campaign_sent", campaign_id=campaign_id, sent=result.sent, total=result.total)
        return result

    async def pause(self, campaign_id: int) -> None:
        await self._set_state(campaign_id, "paused")

    async def resume(self, campaign_id: int) -> None:
        await self._set_state(campaign_id, "running")

    async def cancel(self, campaign_id: int) -> None:
        await self._set_state(campaign_id, "cancelled")

    async def get_state(self, campaign_id: int) -> str:
        return await self._get_state(campaign_id)

    async def send_test(
        self, bot: Bot, *, admin_tg_id: int, text: str, copy_from: tuple[int, int] | None = None
    ) -> bool:
        try:
            if copy_from:
                await bot.copy_message(
                    chat_id=admin_tg_id, from_chat_id=copy_from[0], message_id=copy_from[1]
                )
            else:
                await bot.send_message(chat_id=admin_tg_id, text=text, parse_mode=ParseMode.HTML)
            return True
        except Exception:
            return False

    def _resolve_content(
        self,
        campaign: BroadcastCampaign,
        index: int,
        sample_size: int,
        ab_phase: bool,
        ab_counts: dict[str, int],
    ) -> tuple[str, str | None]:
        base = campaign.content_text or ""
        if not ab_phase:
            return base, None
        if campaign.ab_winner:
            text = campaign.variant_a_text if campaign.ab_winner == "a" else campaign.variant_b_text
            return text or base, campaign.ab_winner
        if index < sample_size:
            # A/B taqsimoti — kriptografik emas, statistik tasodifiylik kifoya.
            variant = random.choice(["a", "b"])  # noqa: S311
            ab_counts[variant] += 1
            text = campaign.variant_a_text if variant == "a" else campaign.variant_b_text
            return text or base, variant
        winner = "a"
        text = campaign.variant_a_text if winner == "a" else campaign.variant_b_text
        return text or base, winner

    @staticmethod
    def _pick_ab_winner(counts: dict[str, int], clicks: dict[str, int]) -> str:
        if clicks["a"] != clicks["b"]:
            return "a" if clicks["a"] > clicks["b"] else "b"
        return "a" if counts["a"] >= counts["b"] else "b"

    async def _deliver(
        self,
        bot: Bot,
        *,
        tg_id: int,
        campaign: BroadcastCampaign,
        text: str,
        markup: InlineKeyboardMarkup | None,
        result: BroadcastResult,
    ) -> tuple[bool, int | None]:
        paid = await self._settings.get_bool("ads.allow_paid_broadcast")
        kwargs: dict[str, Any] = {}
        if paid:
            kwargs["allow_paid_broadcast"] = True
        try:
            if campaign.content_type == ContentType.COPY and campaign.copy_from_chat_id:
                msg = await bot.copy_message(
                    chat_id=tg_id,
                    from_chat_id=campaign.copy_from_chat_id,
                    message_id=campaign.copy_message_id or 0,
                    reply_markup=markup,
                    **kwargs,
                )
                return True, msg.message_id
            sent = await bot.send_message(
                chat_id=tg_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
                **kwargs,
            )
            return True, sent.message_id
        except TelegramForbiddenError:
            await self._mark_blocked(tg_id)
            result.blocked += 1
            return False, None
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after)
            try:
                sent = await bot.send_message(
                    chat_id=tg_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                    **kwargs,
                )
                return True, sent.message_id
            except Exception as retry_exc:
                result.failed += 1
                result.errors.append(f"{tg_id}: {retry_exc}")
                return False, None
        except Exception as exc:
            result.failed += 1
            result.errors.append(f"{tg_id}: {exc}")
            return False, None

    async def _mark_blocked(self, tg_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()
            if user is not None:
                user.is_blocked = True

    async def _log_delivery(
        self,
        campaign_id: int,
        user_id: int,
        tg_id: int,
        status: str,
        *,
        ab_variant: str | None = None,
        message_id: int | None = None,
        error: str | None = None,
    ) -> None:
        async with self._session_factory() as session:
            session.add(
                BroadcastDelivery(
                    campaign_id=campaign_id,
                    user_id=user_id,
                    tg_id=tg_id,
                    status=status,
                    ab_variant=ab_variant,
                    message_id=message_id,
                    error=error,
                )
            )
            await session.commit()

    async def _update_totals(self, campaign_id: int, **fields: int) -> None:
        async with self._session_factory() as session:
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign is None:
                return
            for key, value in fields.items():
                if hasattr(campaign, key):
                    setattr(campaign, key, value)
            await session.commit()

    async def _finish_campaign(
        self, campaign_id: int, status: str, result: BroadcastResult
    ) -> None:
        async with self._session_factory() as session:
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign is None:
                return
            campaign.status = status
            campaign.sent = result.sent
            campaign.blocked = result.blocked
            campaign.skipped_limit = result.skipped_limit
            campaign.skipped_weekly = result.skipped_weekly
            campaign.skipped_quiet = result.skipped_quiet
            campaign.skipped_optout = result.skipped_optout
            campaign.failed = result.failed
            campaign.finished_at = datetime.now(UTC)
            await session.commit()
        await self._redis.delete(_JOB_STATE.format(id=campaign_id))

    async def _set_ab_winner(self, campaign_id: int, winner: str) -> None:
        async with self._session_factory() as session:
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign:
                campaign.ab_winner = winner
                await session.commit()

    async def _sent_today(self, user_id: int) -> int:
        raw = await self._redis.get(_DAILY_ADS_KEY.format(user_id=user_id, day=_day_key()))
        return int(raw or 0)

    async def _sent_week(self, user_id: int) -> int:
        raw = await self._redis.get(_WEEKLY_ADS_KEY.format(user_id=user_id, week=_week_key()))
        return int(raw or 0)

    async def _record_sent(self, user_id: int) -> None:
        day_key = _DAILY_ADS_KEY.format(user_id=user_id, day=_day_key())
        week_key = _WEEKLY_ADS_KEY.format(user_id=user_id, week=_week_key())
        pipe = self._redis.pipeline()
        pipe.incr(day_key)
        pipe.expire(day_key, 86_400, nx=True)
        pipe.incr(week_key)
        pipe.expire(week_key, 604_800, nx=True)
        await pipe.execute()

    async def _set_state(self, campaign_id: int, state: str) -> None:
        await self._redis.set(_JOB_STATE.format(id=campaign_id), state, ex=86_400)

    async def _get_state(self, campaign_id: int) -> str:
        raw = await self._redis.get(_JOB_STATE.format(id=campaign_id))
        return raw.decode() if isinstance(raw, bytes) else (raw or "running")

    @staticmethod
    def _load_markup(campaign: BroadcastCampaign) -> InlineKeyboardMarkup | None:
        if not campaign.reply_markup_json:
            return None
        data = json.loads(campaign.reply_markup_json)
        return InlineKeyboardMarkup.model_validate(data)


def _day_key() -> str:
    return datetime.now(UTC).strftime("%Y%m%d")


def _week_key() -> str:
    return datetime.now(UTC).strftime("%Y%W")
