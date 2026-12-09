"""To'lov oqimlari: Telegram Stars va P2P karta o'tkazmasi.

Telegram siyosati bo'yicha bot ichida raqamli xizmat faqat Stars orqali
sotiladi (ADR-003). P2P — chek surati va admin tasdig'i orqali (ADR-015).
"""

from __future__ import annotations

import html

import structlog
from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    SuccessfulPayment,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.infrastructure.container import Container
from app.modules.payments.infrastructure.model import PaymentProvider
from app.modules.payments.infrastructure.payment_service import SUBSCRIPTION_PERIOD
from app.modules.users.infrastructure.model import User
from app.shared.core.errors import PaymentError
from app.shared.i18n.translator import BoundTranslator

logger = structlog.get_logger(__name__)


class PaymentStates(StatesGroup):
    """P2P chekini kutish holati."""

    waiting_receipt = State()


async def start_stars_payment(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """Telegram Stars invoice yuboradi."""
    price = await container.payments.quote()
    if not price.allows(PaymentProvider.STARS):
        await callback.answer(t("error.payment_failed"), show_alert=True)
        return

    payment = await container.payments.create(user_id=user.id, provider=PaymentProvider.STARS)

    if not isinstance(callback.message, Message) or callback.message.bot is None:
        await callback.answer()
        return

    prices = [LabeledPrice(label=t("pay.stars_title"), amount=price.stars)]
    if price.recurring:
        # Takrorlanuvchi to'lov faqat havola orqali beriladi: `sendInvoice`
        # `subscription_period` ni qabul qilmaydi.
        link = await callback.message.bot.create_invoice_link(
            title=t("pay.stars_title"),
            description=t("pay.subscription_description", stars=price.stars),
            payload=f"pro:{payment.id}",
            currency="XTR",
            prices=prices,
            subscription_period=SUBSCRIPTION_PERIOD,
        )
        await callback.message.answer(
            t("pay.subscription_offer", stars=price.stars),
            parse_mode="HTML",
            reply_markup=InlineKeyboardBuilder()
            .row(InlineKeyboardButton(text=t("pay.subscription_button"), url=link))
            .as_markup(),
        )
        await callback.answer()
        return

    await callback.message.bot.send_invoice(
        chat_id=user.tg_id,
        title=t("pay.stars_title"),
        description=t("pay.stars_description", days=price.days),
        # Stars uchun provider_token bo'sh bo'lishi shart.
        provider_token="",
        currency="XTR",
        prices=prices,
        payload=f"pro:{payment.id}",
    )
    await callback.answer()


async def confirm_pre_checkout(query: PreCheckoutQuery) -> None:
    """To'lovdan oldingi so'rovni tasdiqlaydi.

    Telegram 10 soniya ichida javob kutadi; javob bermaslik to'lovni bekor
    qiladi.
    """
    await query.answer(ok=True)


async def handle_successful_payment(
    message: Message, container: Container, t: BoundTranslator
) -> None:
    """Stars to'lovi muvaffaqiyatli bo'lganda PRO beradi."""
    payment_info = message.successful_payment
    if payment_info is None:  # pragma: no cover — filtr kafolatlaydi
        return

    if payment_info.is_recurring and not payment_info.is_first_recurring:
        await _handle_renewal(message, container, payment_info, t)
        return

    payload = payment_info.invoice_payload or ""
    if not payload.startswith("pro:"):
        logger.warning("unknown_payment_payload", payload=payload)
        return

    try:
        payment_id = int(payload.split(":", 1)[1])
    except ValueError:
        logger.warning("broken_payment_payload", payload=payload)
        return

    try:
        await container.payments.approve(
            payment_id,
            admin_id=0,
            charge_id=payment_info.telegram_payment_charge_id,
            is_subscription=bool(payment_info.is_recurring),
        )
    except PaymentError as exc:
        logger.warning("stars_payment_confirm_failed", error=str(exc))
        await message.answer(t("error.payment_failed"))
        return

    subscription = None
    if message.from_user is not None:
        user = await container.users.by_tg_id(message.from_user.id)
        if user is not None:
            subscription = await container.users.active_subscription(user.id)

    expires = subscription.expires_at.strftime("%Y-%m-%d") if subscription else "—"
    await message.answer(t("pro.activated", expires=expires), parse_mode="HTML")


async def _handle_renewal(
    message: Message, container: Container, payment: SuccessfulPayment, t: BoundTranslator
) -> None:
    """Obuna yangilanganda PRO'ni uzaytiradi.

    Telegram yangilanishda birinchi invoice'ning payload'ini qaytaradi, ya'ni
    unga qarab ish ko'rsak har oy bir xil yozuvni tasdiqlashga urinardik.
    """
    if message.from_user is None:  # pragma: no cover — filtr kafolatlaydi
        return

    user = await container.users.by_tg_id(message.from_user.id)
    if user is None:
        logger.warning("subscription_renewed_user_missing", user_id=message.from_user.id)
        return

    await container.payments.record_renewal(
        user_id=user.id,
        amount=payment.total_amount,
        charge_id=payment.telegram_payment_charge_id,
    )
    subscription = await container.users.active_subscription(user.id)
    expires = subscription.expires_at.strftime("%Y-%m-%d") if subscription else "—"
    await message.answer(t("pay.renewed", expires=expires), parse_mode="HTML")


async def start_p2p_payment(
    callback: CallbackQuery,
    state: FSMContext,
    container: Container,
    user: User,
    t: BoundTranslator,
) -> None:
    """Karta rekvizitlarini ko'rsatadi va chek suratini so'raydi."""
    card, holder = await container.payments.p2p_instructions()
    if not card:
        await callback.answer(t("pay.p2p_not_configured"), show_alert=True)
        return

    price = await container.payments.quote()
    payment = await container.payments.create(user_id=user.id, provider=PaymentProvider.P2P_CARD)

    await state.set_state(PaymentStates.waiting_receipt)
    await state.update_data(payment_id=payment.id)

    if isinstance(callback.message, Message):
        await callback.message.answer(
            t(
                "pay.p2p_instructions",
                card=html.escape(card, quote=False),
                holder=html.escape(holder or "—", quote=False),
                amount=f"{price.uzs:,}".replace(",", " "),
            ),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text=t("common.cancel"), callback_data="pay:cancel")]
                ]
            ),
        )
    await callback.answer()


async def cancel_receipt(callback: CallbackQuery, state: FSMContext, t: BoundTranslator) -> None:
    """Chek kutishdan voz kechish."""
    await state.clear()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer(t("settings.saved"))


async def receive_receipt(
    message: Message, state: FSMContext, container: Container, t: BoundTranslator
) -> None:
    """Chek suratini qabul qilib, admin ko'rigiga yuboradi.

    Hujjat sifatida yuborilgan chek ham shu yerga tushadi — odamlar
    ko'pincha shunday qiladi — va surat so'raladi. Boshqa har qanday xabar
    bu handler'ga umuman yetib kelmaydi: u oddiy yo'l bilan ishlanadi.
    """
    if not message.photo:
        await message.answer(t("pay.receipt_expected"))
        return

    data = await state.get_data()
    payment_id = int(data.get("payment_id", 0))
    if not payment_id:
        await state.clear()
        return

    try:
        await container.payments.attach_receipt(payment_id, file_id=message.photo[-1].file_id)
    except PaymentError:
        await state.clear()
        await message.answer(t("error.payment_failed"))
        return

    await state.clear()
    await message.answer(t("pay.receipt_received"))
    await _notify_admins(message, container, payment_id)


async def show_payment_queue(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Admin uchun kutilayotgan to'lovlar ro'yxati."""
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    pending = await container.payments.pending_review()
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    if not pending:
        await callback.message.edit_text(t("admin.payment_empty"))
        await callback.answer()
        return

    lines = [t("admin.payment_queue", count=len(pending)), ""]
    builder = InlineKeyboardBuilder()
    for payment in pending:
        lines.append(
            t(
                "admin.payment_item",
                id=payment.id,
                amount=payment.amount,
                currency=payment.currency,
                provider=payment.provider,
            )
        )
        builder.row(
            InlineKeyboardButton(text=f"✅ #{payment.id}", callback_data=f"pay:ok:{payment.id}"),
            InlineKeyboardButton(text=f"❌ #{payment.id}", callback_data=f"pay:no:{payment.id}"),
        )

    await callback.message.edit_text(
        "\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup()
    )
    await callback.answer()


async def approve_payment(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Admin to'lovni tasdiqlaydi."""
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    payment_id = int((callback.data or "").rsplit(":", 1)[-1])
    try:
        payment = await container.payments.approve(payment_id, admin_id=callback.from_user.id)
    except PaymentError as exc:
        await callback.answer(str(exc.detail or exc), show_alert=True)
        return

    await callback.answer(t("admin.payment_approved", id=payment_id))
    await _notify_user(callback, container, payment.user_id, "pay.approved")


async def reject_payment(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Admin to'lovni rad etadi."""
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    payment_id = int((callback.data or "").rsplit(":", 1)[-1])
    try:
        payment = await container.payments.reject(payment_id, admin_id=callback.from_user.id)
    except PaymentError as exc:
        await callback.answer(str(exc.detail or exc), show_alert=True)
        return

    await callback.answer(t("admin.payment_rejected", id=payment_id))
    await _notify_user(callback, container, payment.user_id, "pay.rejected", note="")


async def refund_payment(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """`/qaytarish <id>` — Stars to'lovini qaytaradi va PRO'ni bekor qiladi."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    raw = (command.args or "").strip()
    if not raw.isdigit() or message.from_user is None:
        await message.answer(t("admin.refund_usage"), parse_mode="HTML")
        return

    admin_id = message.from_user.id

    payment_id = int(raw)
    try:
        tg_id, charge_id, is_subscription = await container.payments.refundable(payment_id)
    except PaymentError as exc:
        await message.answer(str(exc.detail or exc))
        return

    if message.bot is None:  # pragma: no cover
        return

    # Obuna avval to'xtatiladi: pulni qaytarib, obunani qoldirsak
    # foydalanuvchidan keyingi oy yana pul yechilardi. Bu qadam yiqilsa
    # qaytarishga umuman o'tilmaydi — kutilmagan hisob eng yomon natija.
    if is_subscription:
        try:
            await message.bot.edit_user_star_subscription(
                user_id=tg_id, telegram_payment_charge_id=charge_id, is_canceled=True
            )
        except TelegramAPIError as exc:
            logger.warning("subscription_cancel_failed", payment_id=payment_id, error=str(exc))
            await message.answer(t("admin.refund_cancel_failed", reason=str(exc)))
            return

    # Telegram avval chaqiriladi: u rad etsa bazada hech narsa o'zgarmasligi
    # kerak, aks holda pul qaytmagan holda PRO o'chib ketardi.
    try:
        await message.bot.refund_star_payment(user_id=tg_id, telegram_payment_charge_id=charge_id)
    except TelegramAPIError as exc:
        logger.warning("stars_refund_failed", payment_id=payment_id, error=str(exc))
        await message.answer(t("admin.refund_failed", reason=str(exc)))
        return

    await container.payments.mark_refunded(payment_id, admin_id=admin_id)
    await message.answer(t("admin.refund_done", id=payment_id))
    await _notify_refunded(message, container, tg_id)


async def _notify_refunded(message: Message, container: Container, tg_id: int) -> None:
    """Foydalanuvchiga pul qaytarilganini o'z tilida bildiradi."""
    if message.bot is None:  # pragma: no cover
        return

    user = await container.users.by_tg_id(tg_id)
    t = await container.translator.for_user(user_language=user.language if user else None)
    try:
        await message.bot.send_message(chat_id=tg_id, text=t("pay.refunded"))
    except Exception as exc:
        logger.warning("user_notice_failed", tg_id=tg_id, error=str(exc))


async def _notify_admins(message: Message, container: Container, payment_id: int) -> None:
    """Adminlarga yangi chek kelganini bildiradi."""
    if message.bot is None:  # pragma: no cover
        return

    dynamic = await container.settings.get_list("service.admin_ids")
    recipients = {
        *container.bootstrap.BOOTSTRAP_ADMIN_IDS,
        *(int(item) for item in dynamic),
    }
    for admin_id in recipients:
        try:
            await message.bot.send_message(
                chat_id=admin_id, text=f"💳 Yangi chek: to'lov #{payment_id}"
            )
        except Exception as exc:
            logger.warning("admin_notice_failed", admin_id=admin_id, error=str(exc))


async def _notify_user(
    callback: CallbackQuery,
    container: Container,
    user_db_id: int | None,
    key: str,
    **params: object,
) -> None:
    """Foydalanuvchiga to'lov natijasini bildiradi."""
    if user_db_id is None or callback.message is None:
        return
    bot = callback.message.bot
    if bot is None:  # pragma: no cover
        return

    async with container.session_factory() as session:
        from app.modules.users.infrastructure.model import User as UserModel

        user = await session.get(UserModel, user_db_id)

    if user is None:
        return

    t = await container.translator.for_user(user_language=user.language)
    try:
        await bot.send_message(chat_id=user.tg_id, text=t(key, **params))
    except Exception as exc:
        logger.warning("user_notice_failed", tg_id=user.tg_id, error=str(exc))


def build_router() -> Router:
    """To'lov handler'larini yangi routerga ulaydi."""
    router = Router(name="payments")
    router.callback_query.register(start_stars_payment, F.data == "pro:stars")
    router.callback_query.register(start_p2p_payment, F.data == "pro:p2p")
    router.callback_query.register(show_payment_queue, F.data == "adm:payments")
    router.callback_query.register(approve_payment, F.data.startswith("pay:ok:"))
    router.callback_query.register(reject_payment, F.data.startswith("pay:no:"))
    router.message.register(refund_payment, Command("qaytarish"))
    router.pre_checkout_query.register(confirm_pre_checkout)
    router.message.register(handle_successful_payment, F.successful_payment)
    # Faqat media: aks holda holat HAMMA narsani yutardi. `/start`, `/tarix`
    # va oddiy havola ham "chek suratini yuboring" javobini olardi va bot
    # foydalanuvchi uchun butunlay ishlamay qolardi — chiqish yo'li yo'q edi.
    router.message.register(receive_receipt, PaymentStates.waiting_receipt, F.photo | F.document)
    router.callback_query.register(cancel_receipt, F.data == "pay:cancel")
    return router
