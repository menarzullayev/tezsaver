"""Homiylar, kanallar va slot ijaralari (ADR-002).

Hisob-kitob modeli — vaqt ijarasi: homiy `N` kunlik slot uchun bir marta
to'laydi, nechta obunachi kelgani narxga ta'sir qilmaydi. `SubEvent` faqat
hisobot uchun yoziladi va slotni uzaytirishga ko'ndiradigan yagona argument
bo'lib xizmat qiladi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.model import (
    Placement,
    PlacementStatus,
    Sponsor,
    SponsorChannel,
    SubEvent,
)
from app.shared.core.db import session_scope
from app.shared.core.errors import TezSaverError


class SlotTakenError(TezSaverError):
    """Tanlangan slot shu vaqt oralig'ida band."""

    message_key = "error.slot_taken"


class SlotOutOfRangeError(TezSaverError):
    """Slot raqami `gate.slots` chegarasidan tashqarida."""

    message_key = "error.slot_out_of_range"


@dataclass(frozen=True, slots=True)
class PlacementReport:
    """Homiyga beriladigan hisobot."""

    placement_id: int
    channel_title: str
    slot_no: int
    starts_at: datetime
    ends_at: datetime
    fee: int
    currency: str
    #: Hozir obuna bo'lib turganlar.
    subscribers: int
    #: Slot davomida obuna bo'lganlarning jami soni (chiqib ketganlar bilan).
    ever_subscribed: int = 0

    @property
    def churned(self) -> int:
        """Obuna bo'lib, keyin chiqib ketganlar soni."""
        return max(0, self.ever_subscribed - self.subscribers)

    @property
    def is_active(self) -> bool:
        """Slot hozir faolmi?"""
        now = datetime.now(UTC)
        starts = _aware(self.starts_at)
        ends = _aware(self.ends_at)
        return starts <= now < ends

    @property
    def days_left(self) -> int:
        """Slot tugashiga necha kun qoldi."""
        return max(0, (_aware(self.ends_at) - datetime.now(UTC)).days)


def _aware(value: datetime) -> datetime:
    """SQLite vaqt zonasini yo'qotishi mumkin — UTC deb hisoblaymiz."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class SponsorService:
    """Homiylarni, kanallarni va slotlarni boshqaradi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def add_sponsor(self, *, name: str, contact: str | None = None) -> Sponsor:
        """Yangi homiy qo'shadi."""
        async with session_scope(self._session_factory) as session:
            sponsor = Sponsor(name=name.strip(), contact=contact)
            session.add(sponsor)
            await session.flush()
            return sponsor

    async def add_channel(
        self, *, sponsor_id: int, chat_id: int, title: str, invite_link: str
    ) -> SponsorChannel:
        """Homiyga kanal qo'shadi."""
        async with session_scope(self._session_factory) as session:
            channel = SponsorChannel(
                sponsor_id=sponsor_id,
                chat_id=chat_id,
                title=title.strip(),
                invite_link=invite_link.strip(),
            )
            session.add(channel)
            await session.flush()
            return channel

    async def deactivate_channel(self, chat_id: int) -> SponsorChannel | None:
        """Kanalni gate'dan chiqaradi. Topilmasa yoki allaqachon o'chiq bo'lsa `None`.

        Slot bekor qilinmaydi — bu pul masalasi va admin qaroriga qoldiriladi.
        Bu yerdagi yagona maqsad: bot kira olmaydigan kanal butun gate'ni
        to'sib qo'ymasligi.
        """
        async with session_scope(self._session_factory) as session:
            channel = (
                await session.execute(
                    select(SponsorChannel).where(
                        SponsorChannel.chat_id == chat_id,
                        SponsorChannel.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if channel is None:
                return None
            channel.is_active = False
            await session.flush()
            await session.refresh(channel, ["sponsor"])
            return channel

    async def set_auto_approve(self, channel_id: int, *, enabled: bool) -> SponsorChannel:
        """Kanalning kirish so'rovlarini bot tasdiqlashini yoqadi/o'chiradi.

        Raises:
            TezSaverError: kanal topilmadi.
        """
        async with session_scope(self._session_factory) as session:
            channel = await session.get(SponsorChannel, channel_id)
            if channel is None:
                raise TezSaverError("kanal topilmadi", channel_id=channel_id)
            channel.auto_approve = enabled
            await session.flush()
            return channel

    async def rent_slot(
        self,
        *,
        channel_id: int,
        slot_no: int,
        days: int,
        fee: int,
        currency: str = "UZS",
        starts_at: datetime | None = None,
    ) -> Placement:
        """Slotni ijaraga beradi.

        Raises:
            SlotOutOfRangeError: slot raqami `gate.slots` dan katta.
            SlotTakenError: slot shu oraliqda band.
        """
        max_slots = await self._settings.get_int("gate.slots")
        if not 1 <= slot_no <= max_slots:
            raise SlotOutOfRangeError(
                f"slot {slot_no} mavjud emas (1..{max_slots})",
                slot_no=slot_no,
                maximum=max_slots,
            )

        start = starts_at or datetime.now(UTC)
        end = start + timedelta(days=days)

        async with session_scope(self._session_factory) as session:
            clash = (
                await session.execute(
                    select(Placement).where(
                        Placement.slot_no == slot_no,
                        Placement.status.in_([PlacementStatus.ACTIVE, PlacementStatus.SCHEDULED]),
                        Placement.starts_at < end,
                        Placement.ends_at > start,
                    )
                )
            ).scalar_one_or_none()
            if clash is not None:
                raise SlotTakenError(
                    f"slot {slot_no} {clash.starts_at:%Y-%m-%d} dan band",
                    slot_no=slot_no,
                    until=clash.ends_at,
                )

            placement = Placement(
                channel_id=channel_id,
                slot_no=slot_no,
                starts_at=start,
                ends_at=end,
                fee=fee,
                currency=currency,
                status=(
                    PlacementStatus.ACTIVE
                    if start <= datetime.now(UTC)
                    else PlacementStatus.SCHEDULED
                ),
            )
            session.add(placement)
            await session.flush()
            return placement

    async def cancel(self, placement_id: int) -> Placement:
        """Slotni bekor qiladi.

        Raises:
            TezSaverError: slot topilmadi.
        """
        async with session_scope(self._session_factory) as session:
            placement = await session.get(Placement, placement_id)
            if placement is None:
                raise TezSaverError("slot topilmadi", placement_id=placement_id)
            placement.status = PlacementStatus.CANCELLED
            await session.flush()
            return placement

    async def refresh_statuses(self, *, now: datetime | None = None) -> tuple[int, int]:
        """Slot holatlarini vaqtga qarab yangilaydi.

        Returns:
            `(faollashtirilgan, yakunlangan)` juftligi.
        """
        moment = now or datetime.now(UTC)
        activated = finished = 0

        async with session_scope(self._session_factory) as session:
            rows = (
                (
                    await session.execute(
                        select(Placement).where(
                            Placement.status.in_(
                                [PlacementStatus.SCHEDULED, PlacementStatus.ACTIVE]
                            )
                        )
                    )
                )
                .scalars()
                .all()
            )
            for placement in rows:
                starts, ends = _aware(placement.starts_at), _aware(placement.ends_at)
                if placement.status == PlacementStatus.SCHEDULED and starts <= moment < ends:
                    placement.status = PlacementStatus.ACTIVE
                    activated += 1
                elif placement.status == PlacementStatus.ACTIVE and ends <= moment:
                    placement.status = PlacementStatus.FINISHED
                    finished += 1

        return activated, finished

    async def sweep_expired(self) -> list[int]:
        """Muddati tugagan slotlarni yopadi va ularning ID'larini qaytaradi.

        `refresh_statuses` faqat sanaydi; bu yerda **qaysi** slot yopilgani
        kerak, chunki har biri uchun adminga uzaytirish taklifi yuboriladi.
        Uzaytirish eng arzon daromad: mijoz allaqachon bor.
        """
        moment = datetime.now(UTC)
        closed: list[int] = []
        async with session_scope(self._session_factory) as session:
            rows = (
                (
                    await session.execute(
                        select(Placement).where(Placement.status == PlacementStatus.ACTIVE)
                    )
                )
                .scalars()
                .all()
            )
            for placement in rows:
                if _aware(placement.ends_at) <= moment:
                    placement.status = PlacementStatus.FINISHED
                    closed.append(placement.id)
        return closed

    async def report(self, placement_id: int) -> PlacementReport | None:
        """Slot bo'yicha hisobot: nechta obunachi kelgani.

        Homiy nima olganini ko'rmasa, slotni uzaytirmaydi — shuning uchun
        `SubEvent` hisob-kitobga kirmasa ham yoziladi.
        """
        async with self._session_factory() as session:
            placement = (
                await session.execute(
                    select(Placement)
                    .options(selectinload(Placement.channel))
                    .where(Placement.id == placement_id)
                )
            ).scalar_one_or_none()
            if placement is None:
                return None

            # Ikki raqam ataylab ajratilgan: homiyga ko'rsatiladigan
            # "obunachilar" chiqib ketganlarni ham sanasa, hisobot haqiqatdan
            # katta bo'lib chiqadi va bu sotuvda aldash bo'ladi.
            subscribers = (
                await session.scalar(
                    select(func.count())
                    .select_from(SubEvent)
                    .where(SubEvent.placement_id == placement_id, SubEvent.left_at.is_(None))
                )
                or 0
            )
            ever = (
                await session.scalar(
                    select(func.count())
                    .select_from(SubEvent)
                    .where(SubEvent.placement_id == placement_id)
                )
                or 0
            )

            return PlacementReport(
                placement_id=placement.id,
                channel_title=placement.channel.title,
                slot_no=placement.slot_no,
                starts_at=placement.starts_at,
                ends_at=placement.ends_at,
                fee=placement.fee,
                currency=placement.currency,
                subscribers=int(subscribers),
                ever_subscribed=int(ever),
            )

    async def list_placements(self, *, only_active: bool = False) -> list[PlacementReport]:
        """Barcha slotlar bo'yicha hisobot."""
        async with self._session_factory() as session:
            stmt = select(Placement).options(selectinload(Placement.channel))
            if only_active:
                stmt = stmt.where(Placement.status == PlacementStatus.ACTIVE)
            rows = (await session.execute(stmt.order_by(Placement.slot_no))).scalars().all()
            ids = [row.id for row in rows]

            counts: dict[int, int] = {}
            if ids:
                result = await session.execute(
                    select(SubEvent.placement_id, func.count())
                    .where(SubEvent.placement_id.in_(ids))
                    .group_by(SubEvent.placement_id)
                )
                counts = {int(pid): int(total) for pid, total in result.all()}

            return [
                PlacementReport(
                    placement_id=row.id,
                    channel_title=row.channel.title,
                    slot_no=row.slot_no,
                    starts_at=row.starts_at,
                    ends_at=row.ends_at,
                    fee=row.fee,
                    currency=row.currency,
                    subscribers=counts.get(row.id, 0),
                )
                for row in rows
            ]

    async def list_sponsors(self) -> list[Sponsor]:
        """Barcha homiylar (kanallari bilan)."""
        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Sponsor)
                        .options(selectinload(Sponsor.channels))
                        .order_by(Sponsor.name)
                    )
                )
                .scalars()
                .all()
            )
        return list(rows)
