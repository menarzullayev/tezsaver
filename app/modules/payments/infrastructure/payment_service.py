"""To'lovlar.

Telegram siyosati bo'yicha bot **ichida** raqamli xizmat faqat Stars orqali
sotiladi (ADR-003). Click, Payme va P2P karta tashqi sahifada bajariladi;
P2P esa admin tomonidan qo'lda tasdiqlanadi (ADR-015).

Narxlar va yoqilgan usullar sozlamalardan olinadi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.payments.infrastructure.model import (
    Payment,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
)
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.modules.users.infrastructure.service import UserService
from app.shared.core.db import session_scope
from app.shared.core.errors import PaymentError

logger = structlog.get_logger(__name__)

#: Bir tranzaksiyada tozalanadigan chek soni (texnik parametr).
_PURGE_BATCH = 10_000


@dataclass(frozen=True, slots=True)
class PriceQuote:
    """PRO obunaning joriy narxi."""

    stars: int
    uzs: int
    days: int
    methods: tuple[str, ...]
    #: Stars takrorlanuvchi obuna sifatida sotiladimi. Ekran ham, tugma ham,
    #: invoice ham shu yagona qiymatga qaraydi — aks holda tugma "to'lash"
    #: deb turib har oylik majburiyat bergan bo'lardi.
    recurring: bool = False

    def allows(self, provider: str) -> bool:
        """Usul yoqilganmi?"""
        return provider in self.methods


#: Telegram takrorlanuvchi to'lov uchun boshqa davrni qabul qilmaydi.
SUBSCRIPTION_DAYS: Final[int] = 30
SUBSCRIPTION_PERIOD: Final[int] = SUBSCRIPTION_DAYS * 24 * 60 * 60

#: Har bir usul ishlashi uchun to'ldirilgan bo'lishi shart bo'lgan sozlama.
#: `stars` ro'yxatda yo'q — u Telegram'ning o'zida, qo'shimcha sozlamasiz.
METHOD_REQUIRES: Final[dict[str, str]] = {
    "click": "payments.click_secret",
    "payme": "payments.payme_secret",
    "p2p_card": "payments.p2p_card_number",
}


class PaymentService:
    """To'lovlarni yaratadi, tasdiqlaydi va PRO obunani beradi."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        users: UserService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._users = users

    async def quote(self) -> PriceQuote:
        """Joriy narxni va **haqiqatan ishlaydigan** usullarni qaytaradi.

        Usul reyestrda yoqilgan bo'lishi yetarli emas: Click uchun secret,
        P2P uchun karta raqami ham kerak. Ular bo'sh bo'lsa usul ko'rsatilmaydi
        — aks holda foydalanuvchi tanlab, buzilgan oqimga tushardi. Admin
        qiymatni kiritishi bilan usul o'zi paydo bo'ladi.
        """
        methods = await self._settings.get_list("payments.methods_enabled")
        usable: list[str] = []
        for item in methods:
            name = str(item)
            required = METHOD_REQUIRES.get(name)
            if required and not (await self._settings.get_str(required)).strip():
                continue
            usable.append(name)

        days = await self._settings.get_int("pro.duration_days")
        recurring = await self._settings.get_bool("payments.stars_subscription")
        if recurring and days != SUBSCRIPTION_DAYS:
            # Telegram `subscription_period` uchun faqat 30 kunni qabul
            # qiladi; boshqa muddatda obuna har oy pul yechib boshqa muddat
            # bergan bo'lardi.
            logger.info(
                "subscription_disabled_unsupported_duration",
                pro_duration_days=days,
                supported_days=SUBSCRIPTION_DAYS,
            )
            recurring = False

        return PriceQuote(
            stars=await self._settings.get_int("pro.price_stars"),
            uzs=await self._settings.get_int("pro.price_uzs"),
            days=days,
            methods=tuple(usable),
            recurring=recurring,
        )

    async def create(
        self,
        *,
        user_id: int,
        provider: str,
        purpose: str = PaymentPurpose.PRO_SUBSCRIPTION,
        external_id: str | None = None,
    ) -> Payment:
        """Kutilayotgan to'lov yozuvini yaratadi.

        Raises:
            PaymentError: usul o'chirilgan.
        """
        price = await self.quote()
        if not price.allows(provider):
            raise PaymentError(f"to'lov usuli o'chirilgan: {provider}", provider=provider)

        amount, currency = (
            (price.stars, "XTR") if provider == PaymentProvider.STARS else (price.uzs, "UZS")
        )

        async with session_scope(self._session_factory) as session:
            payment = Payment(
                user_id=user_id,
                provider=provider,
                purpose=purpose,
                status=PaymentStatus.PENDING,
                amount=amount,
                currency=currency,
                external_id=external_id,
            )
            session.add(payment)
            await session.flush()
            return payment

    async def record_renewal(self, *, user_id: int, amount: int, charge_id: str) -> Payment:
        """Obuna yangilanishini yangi to'lov sifatida yozadi va PRO'ni uzaytiradi.

        Telegram takrorlanuvchi to'lovda invoice'ning **o'sha payload'ini**
        qaytaradi, ya'ni birinchi to'lov yozuvi ko'rsatiladi. Uni qayta
        tasdiqlash "allaqachon to'langan" xatosini berardi va daromad
        yozilmasdan qolardi — shuning uchun har yangilanish alohida yozuv
        oladi. Har birining o'z `charge_id` si bor, ya'ni alohida
        qaytarilishi ham mumkin.
        """
        async with session_scope(self._session_factory) as session:
            payment = Payment(
                user_id=user_id,
                provider=PaymentProvider.STARS,
                purpose=PaymentPurpose.PRO_SUBSCRIPTION,
                status=PaymentStatus.PAID,
                amount=amount,
                currency="XTR",
                charge_id=charge_id[:128],
                is_subscription=True,
                reviewed_at=datetime.now(UTC),
            )
            session.add(payment)
            await session.flush()
            payment_id = payment.id
            snapshot = payment

        subscription = await self._users.grant_pro(user_id, payment_id=payment_id)
        logger.info(
            "subscription_renewed",
            user_id=user_id,
            payment_id=payment_id,
            expires_at=subscription.expires_at,
        )
        return snapshot

    async def record_paid_media(self, *, tg_id: int, payload: str) -> Payment | None:
        """Stars evaziga sotilgan faylni daromad sifatida yozadi.

        `PaidMediaPurchased` yangilanishi to'langan Stars sonini bermaydi,
        shuning uchun narx yuborish paytida payload oxiriga yoziladi. Payload
        buzuq bo'lsa yozuv baribir yaratiladi — sotuv bo'lgani daromad
        summasidan muhimroq.
        """
        stars = 0
        head, _, tail = payload.rpartition(":")
        if head and tail.isdigit():
            stars = int(tail)

        async with session_scope(self._session_factory) as session:
            user_id = await session.scalar(select(User.id).where(User.tg_id == tg_id))
            if user_id is None:  # pragma: no cover — to'lovchi allaqachon ro'yxatda
                logger.warning("paid_media_buyer_missing", tg_id=tg_id)
                return None
            payment = Payment(
                user_id=user_id,
                provider=PaymentProvider.STARS,
                purpose=PaymentPurpose.PAID_MEDIA,
                status=PaymentStatus.PAID,
                amount=stars,
                currency="XTR",
                external_id=payload[:128],
            )
            session.add(payment)
            await session.flush()
            logger.info("paid_media_sold", payload=payload, stars=stars)
            return payment

    async def attach_receipt(self, payment_id: int, *, file_id: str) -> Payment:
        """P2P chek suratini biriktiradi va admin ko'rigiga yuboradi.

        Raises:
            PaymentError: to'lov topilmadi yoki holati mos emas.
        """
        async with session_scope(self._session_factory) as session:
            payment = await session.get(Payment, payment_id)
            if payment is None:
                raise PaymentError("to'lov topilmadi", payment_id=payment_id)
            if payment.status not in (PaymentStatus.PENDING, PaymentStatus.REJECTED):
                raise PaymentError("to'lov allaqachon ko'rib chiqilgan", payment_id=payment_id)

            payment.receipt_file_id = file_id
            payment.status = PaymentStatus.AWAITING_REVIEW
            await session.flush()
            return payment

    async def approve(
        self,
        payment_id: int,
        *,
        admin_id: int,
        charge_id: str | None = None,
        is_subscription: bool = False,
    ) -> Payment:
        """To'lovni tasdiqlaydi va PRO obunani beradi.

        Ikki marta tasdiqlash obunani ikki barobar uzaytirib yubormasligi
        uchun holat tekshiriladi.

        `charge_id` — Telegram bergan `telegram_payment_charge_id`. Faqat
        Stars oqimida keladi va **shu paytda** saqlanishi kerak: keyinchalik
        uni tiklashning yo'li yo'q, ya'ni saqlanmagan to'lov abadiy
        qaytarilmaydigan bo'lib qoladi.

        Raises:
            PaymentError: to'lov topilmadi yoki allaqachon to'langan.
        """
        async with session_scope(self._session_factory) as session:
            payment = await session.get(Payment, payment_id)
            if payment is None:
                raise PaymentError("to'lov topilmadi", payment_id=payment_id)
            if payment.status == PaymentStatus.PAID:
                raise PaymentError("to'lov allaqachon tasdiqlangan", payment_id=payment_id)

            payment.status = PaymentStatus.PAID
            payment.reviewed_by = admin_id
            payment.reviewed_at = datetime.now(UTC)
            if charge_id:
                payment.charge_id = charge_id[:128]
            if is_subscription:
                payment.is_subscription = True
            user_id = payment.user_id
            purpose = payment.purpose
            await session.flush()
            snapshot = payment

        if purpose == PaymentPurpose.PRO_SUBSCRIPTION and user_id is not None:
            subscription = await self._users.grant_pro(user_id, payment_id=payment_id)
            logger.info(
                "pro_granted",
                user_id=user_id,
                payment_id=payment_id,
                expires_at=subscription.expires_at,
            )
        return snapshot

    async def reject(self, payment_id: int, *, admin_id: int, note: str = "") -> Payment:
        """To'lovni rad etadi.

        Raises:
            PaymentError: to'lov topilmadi yoki allaqachon to'langan.
        """
        async with session_scope(self._session_factory) as session:
            payment = await session.get(Payment, payment_id)
            if payment is None:
                raise PaymentError("to'lov topilmadi", payment_id=payment_id)
            if payment.status == PaymentStatus.PAID:
                raise PaymentError("to'langan to'lovni rad etib bo'lmaydi", payment_id=payment_id)

            payment.status = PaymentStatus.REJECTED
            payment.reviewed_by = admin_id
            payment.reviewed_at = datetime.now(UTC)
            payment.note = note or None
            await session.flush()
            return payment

    async def mark_refunded(self, payment_id: int, *, admin_id: int) -> Payment:
        """Qaytarilgan to'lovni belgilaydi va PRO obunani bekor qiladi.

        Telegram API chaqiruvi bu yerda emas — servis bazaga tegadi, bot
        chaqiruvi handler'da qoladi (qolgan servislar ham shunday).

        Raises:
            PaymentError: to'lov topilmadi, to'lanmagan yoki `charge_id` yo'q.
        """
        async with session_scope(self._session_factory) as session:
            payment = await session.get(Payment, payment_id)
            if payment is None:
                raise PaymentError("to'lov topilmadi", payment_id=payment_id)
            if payment.status != PaymentStatus.PAID:
                raise PaymentError("faqat to'langan to'lov qaytariladi", payment_id=payment_id)

            payment.status = PaymentStatus.REFUNDED
            payment.reviewed_by = admin_id
            payment.reviewed_at = datetime.now(UTC)
            user_id = payment.user_id
            purpose = payment.purpose
            await session.flush()
            snapshot = payment

        if purpose == PaymentPurpose.PRO_SUBSCRIPTION and user_id is not None:
            await self._users.revoke_pro(user_id)
            logger.info("pro_revoked", user_id=user_id, payment_id=payment_id)
        return snapshot

    async def refundable(self, payment_id: int) -> tuple[int, str, bool]:
        """Qaytarish uchun kerakli `(tg_id, charge_id, obunami)`.

        Raises:
            PaymentError: to'lov topilmadi, to'lanmagan, `charge_id` yo'q yoki
                foydalanuvchi o'chirilgan.
        """
        async with session_scope(self._session_factory) as session:
            payment = await session.get(Payment, payment_id)
            if payment is None:
                raise PaymentError("to'lov topilmadi", payment_id=payment_id)
            if payment.status != PaymentStatus.PAID:
                raise PaymentError("faqat to'langan to'lov qaytariladi", payment_id=payment_id)
            if not payment.charge_id:
                raise PaymentError(
                    "charge_id saqlanmagan — bu to'lov qaytarilmaydi", payment_id=payment_id
                )
            user_id = payment.user_id
            charge_id = str(payment.charge_id)
            is_subscription = payment.is_subscription

        if user_id is None:
            raise PaymentError("to'lov egasi topilmadi", payment_id=payment_id)
        user = await self._users.by_id(user_id)
        if user is None:
            raise PaymentError("to'lov egasi topilmadi", payment_id=payment_id)
        return user.tg_id, charge_id, is_subscription

    async def pending_review(self, *, limit: int | None = None) -> list[Payment]:
        """Admin ko'rigini kutayotgan to'lovlar (eng eskisi birinchi).

        Sahifa hajmi `ui.payment_queue_size` sozlamasidan olinadi.
        """
        page_size = limit or await self._settings.get_int("ui.payment_queue_size")
        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Payment)
                        .where(Payment.status == PaymentStatus.AWAITING_REVIEW)
                        .order_by(Payment.created_at)
                        .limit(page_size)
                    )
                )
                .scalars()
                .all()
            )
        return list(rows)

    async def by_external_id(self, external_id: str) -> Payment | None:
        """Tashqi tizim identifikatori bo'yicha topadi.

        Click/Payme callback'i uchun. Ular hali ulanmagan (`CLAUDE.md`
        dagi "Hali yo'q" ro'yxati), shuning uchun bu metodni hozircha
        faqat testlar chaqiradi — `vulture` ruxsat ro'yxatidagi yozuv
        ham shu sababdan.
        """
        async with self._session_factory() as session:
            return (
                await session.execute(select(Payment).where(Payment.external_id == external_id))
            ).scalar_one_or_none()

    async def purge_old_receipts(self, *, batch: int = _PURGE_BATCH) -> int:
        """Muddati o'tgan chek suratlarini yozuvdan olib tashlaydi.

        Chek — shaxsiy ma'lumot; `payments.p2p_receipt_retention_days`
        muddatidan keyin saqlanmasligi kerak.

        Bo'laklab va bitta `UPDATE` bilan. Ilgari mos yozuvlar ORM
        obyektlari sifatida o'qilar, keyin bittalab tozalanardi — 10M
        foydalanuvchili bazada P2P cheklar yuz minglab bo'lishi mumkin va
        bu butun to'plamni xotiraga tortardi (miqyos.md dagi
        takrorlanuvchi naqsh).

        Returns:
            Tozalangan yozuvlar soni.
        """
        days = await self._settings.get_int("payments.p2p_receipt_retention_days")
        cutoff = datetime.now(UTC) - timedelta(days=days)
        cleaned = 0
        while True:
            async with session_scope(self._session_factory) as session:
                ids = (
                    (
                        await session.execute(
                            select(Payment.id)
                            .where(
                                Payment.receipt_file_id.is_not(None),
                                Payment.created_at < cutoff,
                            )
                            .limit(batch)
                        )
                    )
                    .scalars()
                    .all()
                )
                if not ids:
                    return cleaned
                await session.execute(
                    update(Payment).where(Payment.id.in_(ids)).values(receipt_file_id=None)
                )
                cleaned += len(ids)

    async def p2p_instructions(self) -> tuple[str, str]:
        """P2P o'tkazma uchun karta raqami va egasining ismi."""
        return (
            await self._settings.get_str("payments.p2p_card_number"),
            await self._settings.get_str("payments.p2p_card_holder"),
        )
