"""Kampaniya CRUD, analytics, export va triggerlar."""

from __future__ import annotations

import csv
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from redis.asyncio import Redis
from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.broadcast.infrastructure.model import (
    BroadcastCampaign,
    BroadcastClick,
    BroadcastDelivery,
    BroadcastDraft,
    BroadcastTrigger,
    CampaignStatus,
    ContentType,
    RecurringKind,
)
from app.modules.broadcast.infrastructure.pipeline.segment import (
    Segment,
    audience_count,
    audience_page,
)
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.shared.core.redis import redis_value

#: Bitta tranzaksiyada o'chiriladigan qator soni (texnik parametr).
_PURGE_BATCH = 10_000

#: CSV eksportida bir sahifada o'qiladigan qator soni.
_EXPORT_BATCH = 10_000


class BroadcastCampaignService:
    """Kampaniya hayot sikli va hisobotlar."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def create(
        self,
        *,
        created_by_tg_id: int,
        content_text: str | None = None,
        segment: Segment | None = None,
        include_pro: bool = False,
        is_test: bool = False,
        skip_frequency_cap: bool = False,
        content_type: str = ContentType.TEXT,
        copy_from_chat_id: int | None = None,
        copy_message_id: int | None = None,
        reply_markup_json: str | None = None,
        variant_a_text: str | None = None,
        variant_b_text: str | None = None,
        ab_sample_pct: int | None = None,
        scheduled_at: datetime | None = None,
        recurring: str = RecurringKind.NONE,
        name: str | None = None,
    ) -> BroadcastCampaign:
        seg = segment or Segment()
        # `None` bo'lsa reyestrdan olinadi: qiymat kodda emas, sozlamada
        # turishi kerak (ADR: dinamik sozlamalar).
        if ab_sample_pct is None:
            ab_sample_pct = await self._settings.get_int("ads.ab_sample_pct")

        async with self._session_factory() as session:
            campaign = BroadcastCampaign(
                status=CampaignStatus.SCHEDULED if scheduled_at else CampaignStatus.DRAFT,
                created_by_tg_id=created_by_tg_id,
                name=name,
                segment_json=seg.to_json(),
                content_type=content_type,
                content_text=content_text,
                copy_from_chat_id=copy_from_chat_id,
                copy_message_id=copy_message_id,
                reply_markup_json=reply_markup_json,
                variant_a_text=variant_a_text,
                variant_b_text=variant_b_text,
                ab_sample_pct=ab_sample_pct,
                scheduled_at=scheduled_at,
                recurring=recurring,
                recurring_next_at=scheduled_at,
                is_test=is_test,
                include_pro=include_pro,
                skip_frequency_cap=skip_frequency_cap,
            )
            if not scheduled_at:
                campaign.status = CampaignStatus.DRAFT
            session.add(campaign)
            await session.commit()
            await session.refresh(campaign)
            return campaign

    async def get(self, campaign_id: int) -> BroadcastCampaign | None:
        async with self._session_factory() as session:
            return await session.get(BroadcastCampaign, campaign_id)

    async def list_recent(self, limit: int | None = None) -> list[BroadcastCampaign]:
        """Oxirgi kampaniyalar. Soni `ads.recent_campaigns` dan olinadi."""
        if limit is None:
            limit = await self._settings.get_int("ads.recent_campaigns")
        async with self._session_factory() as session:
            stmt = select(BroadcastCampaign).order_by(desc(BroadcastCampaign.id)).limit(limit)
            return list((await session.execute(stmt)).scalars())

    async def due_scheduled(self) -> list[BroadcastCampaign]:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            stmt = select(BroadcastCampaign).where(
                BroadcastCampaign.status == CampaignStatus.SCHEDULED,
                BroadcastCampaign.scheduled_at <= now,
            )
            return list((await session.execute(stmt)).scalars())

    async def due_recurring(self) -> list[BroadcastCampaign]:
        now = datetime.now(UTC)
        async with self._session_factory() as session:
            stmt = select(BroadcastCampaign).where(
                BroadcastCampaign.recurring != RecurringKind.NONE,
                BroadcastCampaign.recurring_next_at.is_not(None),
                BroadcastCampaign.recurring_next_at <= now,
                BroadcastCampaign.status.in_((CampaignStatus.COMPLETED, CampaignStatus.SCHEDULED)),
            )
            return list((await session.execute(stmt)).scalars())

    async def save_draft(
        self,
        *,
        name: str,
        content_text: str,
        segment: Segment,
        created_by_tg_id: int,
        is_template: bool = False,
        reply_markup_json: str | None = None,
    ) -> BroadcastDraft:
        async with self._session_factory() as session:
            draft = BroadcastDraft(
                name=name,
                is_template=is_template,
                content_text=content_text,
                segment_json=segment.to_json(),
                reply_markup_json=reply_markup_json,
                created_by_tg_id=created_by_tg_id,
            )
            session.add(draft)
            await session.commit()
            await session.refresh(draft)
            return draft

    async def list_drafts(self, *, templates_only: bool = False) -> list[BroadcastDraft]:
        async with self._session_factory() as session:
            stmt = select(BroadcastDraft).order_by(desc(BroadcastDraft.id))
            if templates_only:
                stmt = stmt.where(BroadcastDraft.is_template.is_(True))
            return list((await session.execute(stmt)).scalars())

    async def export_csv(self, campaign_id: int, path: Path, *, batch: int = _EXPORT_BATCH) -> int:
        """Yetkazish yozuvlarini CSV faylga yozadi va qator sonini qaytaradi.

        **Faylga, xotiraga emas.** Ilgari butun tanlov `.all()` bilan ORM
        qatorlariga o'qilar, keyin `io.StringIO` ga yig'ilar, keyin
        handler `.encode()` qilardi — ya'ni bir xil ma'lumot xotirada uch
        nusxada turardi. 2026-09-10 da o'lchandi: 1M yozuvda **+429 MB**,
        ya'ni 10M qabul qiluvchili kampaniyada ~4.3 GB. Admin «CSV»
        tugmasini bosishi botni o'ldirardi.

        Keyset bo'yicha sahifalanadi (`id > last`), shuning uchun xotira
        kampaniya hajmidan qat'i nazar doimiy qoladi.
        """
        written = 0
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["tg_id", "status", "ab_variant", "error", "created_at"])
            last = 0
            while True:
                async with self._session_factory() as session:
                    rows = (
                        await session.execute(
                            select(
                                BroadcastDelivery.id,
                                BroadcastDelivery.tg_id,
                                BroadcastDelivery.status,
                                BroadcastDelivery.ab_variant,
                                BroadcastDelivery.error,
                                BroadcastDelivery.created_at,
                            )
                            .where(
                                BroadcastDelivery.campaign_id == campaign_id,
                                BroadcastDelivery.id > last,
                            )
                            .order_by(BroadcastDelivery.id)
                            .limit(batch)
                        )
                    ).all()
                if not rows:
                    return written
                for row in rows:
                    writer.writerow(row[1:])
                last = rows[-1][0]
                written += len(rows)

    async def analytics_summary(self, campaign_id: int) -> dict[str, int | float]:
        async with self._session_factory() as session:
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign is None:
                return {}
            clicks = await session.scalar(
                select(func.count())
                .select_from(BroadcastClick)
                .where(BroadcastClick.campaign_id == campaign_id)
            )
            total = campaign.total or 1
            return {
                "sent": campaign.sent,
                "total": campaign.total,
                "blocked": campaign.blocked,
                "delivery_rate": round(campaign.sent / total * 100, 1),
                "clicks": clicks or 0,
                "ctr": round((clicks or 0) / max(campaign.sent, 1) * 100, 2),
            }

    async def record_click(self, campaign_id: int, user_id: int, action: str) -> None:
        async with self._session_factory() as session:
            session.add(BroadcastClick(campaign_id=campaign_id, user_id=user_id, action=action))
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign is not None:
                campaign.clicks += 1
            await session.commit()

    async def opt_out(self, tg_id: int) -> bool:
        async with self._session_factory() as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()
            if user is None:
                return False
            user.ads_opt_out = True
            await session.commit()
            return True

    async def set_utm_on_start(self, tg_id: int, utm_source: str) -> None:
        async with self._session_factory() as session:
            user = (
                await session.execute(select(User).where(User.tg_id == tg_id))
            ).scalar_one_or_none()
            if user is None or user.utm_source:
                return
            user.utm_source = utm_source[:64]
            await session.commit()

    async def list_triggers(self) -> list[BroadcastTrigger]:
        """Avtomatik tarqatish triggerlari.

        DIQQAT: trigger tizimi TUGALLANMAGAN. Model, jadval va shu ikki
        metod bor, lekin ularni BAHOLAYDIGAN kod ham, admin ekrani ham
        yo'q — ya'ni yozilgan trigger hech qachon ishga tushmaydi.
        `CLAUDE.md` ham buni tayyor deb ko'rsatmaydi. Tugatishdan oldin
        baholovchi qayerdan chaqirilishini hal qiling (worker? taymer?).
        """
        async with self._session_factory() as session:
            return list((await session.execute(select(BroadcastTrigger))).scalars())

    async def upsert_trigger(
        self, kind: str, threshold: int, content_text: str, *, enabled: bool = True
    ) -> BroadcastTrigger:
        async with self._session_factory() as session:
            existing = (
                await session.execute(select(BroadcastTrigger).where(BroadcastTrigger.kind == kind))
            ).scalar_one_or_none()
            if existing:
                existing.threshold = threshold
                existing.content_text = content_text
                existing.enabled = enabled
                trigger = existing
            else:
                trigger = BroadcastTrigger(
                    kind=kind, threshold=threshold, content_text=content_text, enabled=enabled
                )
                session.add(trigger)
            await session.commit()
            await session.refresh(trigger)
            return trigger

    async def audience_size(self, campaign: BroadcastCampaign) -> int:
        """Auditoriya hajmi — ro'yxatni yuklamasdan."""
        segment = Segment.from_json(campaign.segment_json)
        async with self._session_factory() as session:
            return await audience_count(session, segment, include_pro=campaign.include_pro)

    async def audience_chunks(
        self, campaign: BroadcastCampaign, *, size: int = 1000
    ) -> AsyncGenerator[list[tuple[int, int, User]], None]:
        """Auditoriyani bo'lak-bo'lak beradi.

        Bir million foydalanuvchida to'liq ro'yxat 3 GB egallaydi
        (o'lchangan) — tarqatish shu yerdan o'qiydi.
        """
        segment = Segment.from_json(campaign.segment_json)
        last = 0
        while True:
            # Sessiya HAR SAHIFA uchun ochiladi va darhol yopiladi.
            #
            # Ilgari u butun generator davomida ochiq turardi. Tarqatish
            # sikli esa bekor qilish va pauzada `break` qiladi — o'shanda
            # generator osilib qolar va `async with` tozalashi faqat GC
            # kelganda ishlardi. Ikki oqibati bor edi: havzadan ulanish
            # yo'qolardi (`DB_POOL_SIZE` = 10) va GC noto'g'ri kontekstda
            # `greenlet_spawn` chaqirib, jarayonning async mashinasini
            # buzardi. 2026-09-10 da o'lchandi — bitta pytest ishchisidagi
            # 508 ta test shu sababdan setup'da yiqildi.
            #
            # Keyset paginatsiya buni bepul beradi: har sahifa `id > last`
            # bilan mustaqil so'rov, doimiy sessiya kerak emas.
            async with self._session_factory() as session:
                page = await audience_page(
                    session,
                    segment,
                    include_pro=campaign.include_pro,
                    after=last,
                    size=size,
                )
            if not page:
                return
            yield page
            last = page[-1][0]

    @staticmethod
    def next_recurring_at(kind: str, from_dt: datetime) -> datetime:
        if kind == RecurringKind.DAILY:
            return from_dt + timedelta(days=1)
        if kind == RecurringKind.WEEKLY:
            return from_dt + timedelta(weeks=1)
        if kind == RecurringKind.MONTHLY:
            return from_dt + timedelta(days=30)
        return from_dt

    async def is_quiet_hour(self, user: User) -> bool:
        if not await self._settings.get_bool("ads.quiet_hours_enabled"):
            return False
        start = await self._settings.get_int("ads.quiet_hours_start")
        end = await self._settings.get_int("ads.quiet_hours_end")
        tz_name = user.timezone or await self._settings.get_str("ads.default_timezone")
        try:
            tz = ZoneInfo(tz_name or "Asia/Tashkent")
        except Exception:
            tz = ZoneInfo("Asia/Tashkent")
        hour = datetime.now(tz).hour
        if start <= end:
            return start <= hour < end
        return hour >= start or hour < end

    async def enqueue_api(self, redis: Redis, campaign_id: int) -> None:
        await redis_value(redis.lpush("broadcast:api_queue", str(campaign_id)))

    async def pop_api_queue(self, redis: Redis) -> int | None:
        raw = await redis_value(redis.rpop("broadcast:api_queue"))
        # `rpop` ro'yxat ham qaytarishi mumkin (count berilganda) — bu yerda
        # bittalab olinadi, shuning uchun faqat skalyar qabul qilinadi.
        if isinstance(raw, bytes | str):
            return int(raw)
        return None

    async def update_recurring_next(self, campaign_id: int, next_at: datetime, status: str) -> None:
        async with self._session_factory() as session:
            campaign = await session.get(BroadcastCampaign, campaign_id)
            if campaign:
                campaign.recurring_next_at = next_at
                campaign.status = status
                await session.commit()

    async def validate_api_token(self, token: str) -> bool:
        expected = await self._settings.get_str("ads.api_token")
        return bool(expected) and token == expected

    async def purge_old_deliveries(self, *, batch: int = _PURGE_BATCH) -> int:
        """Eskirgan yetkazish yozuvlarini o'chiradi (kunlik tozalashda).

        Har kampaniya har qabul qiluvchi uchun bitta qator yozadi. 2026-09-10
        da o'lchandi: 10M auditoriyada bu **1.5 GB**, va hech narsa uni
        o'chirmasdi — jadval kampaniyadan kampaniyaga o'saverardi.

        Bo'laklab o'chiriladi: 10M qatorni bitta `DELETE` bilan olib tashlash
        undo log'ni o'stiradi va jadvalni uzoq ushlab turadi.
        """
        days = await self._settings.get_int("ads.delivery_retention_days")
        cutoff = datetime.now(UTC) - timedelta(days=days)
        removed = 0
        while True:
            async with self._session_factory() as session:
                ids = (
                    (
                        await session.execute(
                            select(BroadcastDelivery.id)
                            .where(BroadcastDelivery.created_at < cutoff)
                            .limit(batch)
                        )
                    )
                    .scalars()
                    .all()
                )
                if not ids:
                    return removed
                await session.execute(
                    delete(BroadcastDelivery).where(BroadcastDelivery.id.in_(ids))
                )
                await session.commit()
                removed += len(ids)
