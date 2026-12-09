"""Homiy kanal gate'i — asosiy daromad manbai (ADR-002).

Foydalanuvchi yuklash uchun faol slotdagi kanallarga obuna bo'lishi kerak,
**yoki** PRO obunasi bo'lishi kerak (ADR-013). Slotlar soni sozlamadan
o'qiladi (`gate.slots`, ADR-012).

Obuna tekshiruvi qimmat (har biri Telegram API chaqiruvi), shuning uchun
natija Redis'da `cache.subscription_ttl_seconds` davomida saqlanadi.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

import structlog
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    SponsorChannel,
    SubEvent,
)
from app.modules.users.infrastructure.model import User
from app.shared.core.db import session_scope
from app.shared.core.redis import redis_value

logger = structlog.get_logger(__name__)

#: Obuna hisoblanadigan a'zolik holatlari.
SUBSCRIBED_STATUSES = frozenset({"creator", "administrator", "member"})

_MEMBER_KEY = "gate:member:{chat_id}:{user_id}"
#: Bizga tegishli kanallar to'plami. Telegram homiy kanalidagi **har bir**
#: a'zolik o'zgarishini yuboradi — 100 000 obunachili kanalda bu kuniga
#: minglab yangilanish, va ularning aksariyati begona chatlardan keladi.
#: Ro'yxatni keshlash begona yangilanishni bazaga yetkazmaydi.
_KNOWN_CHATS_KEY = "gate:known_chats"
#: Konversiya hisoblagichlari. Homiyga aytiladigan yagona o'lchov: "har 100
#: ko'rsatishdan nechta obunachi". Redis'da, chunki bu taxminiy ko'rsatkich
#: va yo'qolsa hech narsa buzilmaydi.
_SHOWN_KEY = "gate:shown"
_PASSED_KEY = "gate:passed"


class MembershipChecker(Protocol):
    """Foydalanuvchi kanalga a'zomi — shuni aniqlaydigan manba.

    Ishlab chiqarishda aiogram `Bot` ustidagi adapter, testlarda esa haqiqiy
    lokal Bot API serveriga ulangan o'sha adapterning o'zi ishlatiladi.
    """

    async def is_member(self, chat_id: int, user_id: int) -> bool:
        """Foydalanuvchi kanalga a'zoligini qaytaradi."""
        ...


@dataclass(frozen=True, slots=True)
class GateChannel:
    """Gate ekranida ko'rsatiladigan kanal."""

    placement_id: int
    channel_id: int
    chat_id: int
    title: str
    invite_link: str
    slot_no: int


@dataclass(frozen=True, slots=True)
class GateDecision:
    """Gate tekshiruvi natijasi."""

    passed: bool
    missing: tuple[GateChannel, ...]
    reason: str

    @property
    def requires_action(self) -> bool:
        """Foydalanuvchiga gate ekrani ko'rsatilishi kerakmi?"""
        return not self.passed


class GateService:
    """Faol slotlarni topadi va obunani tekshiradi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        redis: Redis,
        checker: MembershipChecker,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._redis = redis
        self._checker = checker

    async def active_channels(self, *, now: datetime | None = None) -> list[GateChannel]:
        """Hozir faol bo'lgan slotlardagi kanallar ro'yxati.

        Slotlar soni `gate.slots` sozlamasi bilan cheklanadi va `slot_no`
        bo'yicha tartiblanadi.
        """
        moment = now or datetime.now(UTC)
        limit = await self._settings.get_int("gate.slots")

        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Placement)
                        .options(selectinload(Placement.channel))
                        .where(
                            Placement.status == PlacementStatus.ACTIVE,
                            Placement.starts_at <= moment,
                            Placement.ends_at > moment,
                        )
                        .order_by(Placement.slot_no)
                    )
                )
                .scalars()
                .all()
            )

        channels: list[GateChannel] = []
        seen_slots: set[int] = set()
        for placement in rows:
            channel: SponsorChannel = placement.channel
            if not channel.is_active or placement.slot_no in seen_slots:
                continue
            seen_slots.add(placement.slot_no)
            channels.append(
                GateChannel(
                    placement_id=placement.id,
                    channel_id=channel.id,
                    chat_id=channel.chat_id,
                    title=channel.title,
                    invite_link=channel.invite_link,
                    slot_no=placement.slot_no,
                )
            )
            if len(channels) >= limit:
                break
        return channels

    async def check(
        self, user_id: int, *, is_pro: bool, now: datetime | None = None
    ) -> GateDecision:
        """Foydalanuvchi gate'dan o'ta oladimi?

        PRO obunachilar va gate o'chirilgan holat darhol o'tkaziladi.
        """
        if is_pro:
            return GateDecision(True, (), "pro")

        if not await self._settings.get_bool("gate.enabled"):
            return GateDecision(True, (), "disabled")

        channels = await self.active_channels(now=now)
        if not channels:
            return GateDecision(True, (), "no_active_sponsors")

        missing: list[GateChannel] = []
        for channel in channels:
            if not await self._is_member_cached(channel.chat_id, user_id):
                missing.append(channel)

        if missing:
            return GateDecision(False, tuple(missing), "subscription_required")
        return GateDecision(True, (), "subscribed")

    async def mark_left(self, chat_id: int, user_id: int) -> int:
        """Foydalanuvchi kanaldan chiqqanini yozadi va a'zolik keshini tozalaydi.

        Yozuv o'chirilmaydi: homiyga "hozir nechta obunachi bor" va "jami
        nechtasi bo'lgan" ikkalasi ham kerak.

        Returns:
            Belgilangan hodisalar soni (kanal bir nechta slotda bo'lishi mumkin).
        """
        await self.invalidate_membership(chat_id, user_id)
        if not await self.is_known_chat(chat_id):
            return 0
        async with session_scope(self._session_factory) as session:
            user_db_id = await session.scalar(select(User.id).where(User.tg_id == user_id))
            if user_db_id is None:
                return 0
            rows = (
                (
                    await session.execute(
                        select(SubEvent)
                        .join(Placement, Placement.id == SubEvent.placement_id)
                        .join(SponsorChannel, SponsorChannel.id == Placement.channel_id)
                        .where(
                            SponsorChannel.chat_id == chat_id,
                            SubEvent.user_id == user_db_id,
                            SubEvent.left_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            now = datetime.now(UTC)
            for row in rows:
                row.left_at = now
            return len(rows)

    async def count_shown(self) -> None:
        """Gate ko'rsatilganini sanaydi."""
        with suppress(RedisError):
            await self._redis.incr(_SHOWN_KEY)

    async def count_passed(self) -> None:
        """Gate o'tilganini sanaydi."""
        with suppress(RedisError):
            await self._redis.incr(_PASSED_KEY)

    async def conversion(self) -> tuple[int, int]:
        """(ko'rsatilgan, o'tilgan) — homiyga ko'rsatiladigan konversiya."""
        with suppress(RedisError):
            shown = int(await self._redis.get(_SHOWN_KEY) or 0)
            passed = int(await self._redis.get(_PASSED_KEY) or 0)
            return shown, passed
        return 0, 0  # pragma: no cover — Redis yiqilgan

    async def is_known_chat(self, chat_id: int) -> bool:
        """Shu chat bizning homiy kanalimizmi?

        Javob Redis'da qisqa muddat saqlanadi: begona chatdan kelgan
        yangilanish bazaga umuman bormaydi. Kesh o'chirilgan yoki Redis
        javob bermasa bazadan o'qiladi — noto'g'ri "yo'q" javobi kanalni
        jimgina gate'dan chiqarib yuborardi.
        """
        ttl = await self._settings.get_int("cache.known_chats_ttl_seconds")
        if ttl > 0:
            with suppress(RedisError):
                if await self._redis.exists(_KNOWN_CHATS_KEY):
                    return bool(
                        await redis_value(self._redis.sismember(_KNOWN_CHATS_KEY, str(chat_id)))
                    )

        async with self._session_factory() as session:
            chats = (
                (
                    await session.execute(
                        select(SponsorChannel.chat_id).where(SponsorChannel.is_active.is_(True))
                    )
                )
                .scalars()
                .all()
            )
        if ttl > 0 and chats:
            with suppress(RedisError):
                await redis_value(self._redis.sadd(_KNOWN_CHATS_KEY, *(str(c) for c in chats)))
                await self._redis.expire(_KNOWN_CHATS_KEY, ttl)
        return chat_id in set(chats)

    async def forget_known_chats(self) -> None:
        """Kanal ro'yxati keshini tozalaydi (kanal qo'shilganda yoki o'chganda)."""
        with suppress(RedisError):
            await self._redis.delete(_KNOWN_CHATS_KEY)

    async def should_auto_approve(self, chat_id: int) -> bool:
        """Shu kanalning kirish so'rovlarini bot tasdiqlaydimi?

        Faqat faol slotga ega kanallar tasdiqlanadi: muddati tugagan homiy
        kanaliga yangi obunachi haydab berish uchun sabab yo'q.
        """
        if not await self.is_known_chat(chat_id):
            return False
        async with self._session_factory() as session:
            return bool(
                await session.scalar(
                    select(SponsorChannel.auto_approve).where(
                        SponsorChannel.chat_id == chat_id,
                        SponsorChannel.is_active.is_(True),
                        SponsorChannel.auto_approve.is_(True),
                    )
                )
            )

    async def record_subscriptions(self, user_db_id: int, channels: list[GateChannel]) -> int:
        """Obuna hodisalarini hisobot uchun yozadi (hisob-kitobga ta'sir qilmaydi).

        Bir foydalanuvchi + bir `Placement` uchun bir marta yoziladi.

        Returns:
            Yangi yozilgan hodisalar soni.
        """
        if not channels:
            return 0

        written = 0
        async with session_scope(self._session_factory) as session:
            for channel in channels:
                exists = (
                    await session.execute(
                        select(SubEvent).where(
                            SubEvent.placement_id == channel.placement_id,
                            SubEvent.user_id == user_db_id,
                        )
                    )
                ).scalar_one_or_none()
                if exists is not None:
                    # Chiqib ketgan odam qaytib keldi: yozuv qayta ochiladi,
                    # aks holda u abadiy "chiqib ketgan" bo'lib qolardi.
                    exists.left_at = None
                    continue
                session.add(
                    SubEvent(
                        placement_id=channel.placement_id,
                        user_id=user_db_id,
                        first_seen_at=datetime.now(UTC),
                    )
                )
                written += 1
        return written

    async def invalidate_membership(self, chat_id: int, user_id: int) -> None:
        """Obuna keshini tozalaydi (foydalanuvchi «Tasdiqlash» bosganda)."""
        await self._redis.delete(_MEMBER_KEY.format(chat_id=chat_id, user_id=user_id))

    async def _is_member_cached(self, chat_id: int, user_id: int) -> bool:
        """Keshdan o'qiydi, bo'lmasa Telegram'dan so'raydi."""
        key = _MEMBER_KEY.format(chat_id=chat_id, user_id=user_id)
        cached = await self._redis.get(key)
        if cached is not None:
            return bool(cached == "1")

        try:
            member = await self._checker.is_member(chat_id, user_id)
        except (TelegramAPIError, TelegramNetworkError, TimeoutError, OSError) as exc:
            # Telegram vaqtincha javob bermasa foydalanuvchini bloklab
            # qo'ymaymiz — gate xatosi tufayli xizmat to'xtashi noto'g'ri.
            # Natija keshlanmaydi: keyingi so'rovda qayta uriniladi.
            logger.warning("subscription_check_failed", chat_id=chat_id, error=str(exc))
            return True
        except Exception:
            # Bu tarmoq muammosi emas, bizning kodimizdagi xatolik (masalan,
            # javobni tahlil qilib bo'lmadi). Uni jimgina "o'tkazib yuborish"
            # gate'ni butunlay ishlamas holga keltiradi va homiy daromadi
            # sababsiz yo'qoladi — shuning uchun baland ovozda xabar beramiz.
            logger.exception("subscription_check_unexpected_error", chat_id=chat_id)
            raise

        ttl = await self._settings.get_int("cache.subscription_ttl_seconds")
        if ttl > 0:
            await self._redis.set(key, "1" if member else "0", ex=ttl)
        return member
