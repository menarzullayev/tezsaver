"""To'lov oqimlari boshidan oxirigacha.

Stars invoice haqiqiy `sendInvoice` chaqiruvi orqali test serveriga boradi;
P2P oqimi esa chek suratidan admin tasdig'igacha to'liq kuzatiladi.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, PhotoSize, Update
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.infrastructure.container import Container
from app.modules.payments.infrastructure.model import Payment, PaymentProvider, PaymentStatus
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import (
    make_callback,
    make_message,
    make_pre_checkout,
    make_successful_payment,
)

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 920_002


def _make_photo_update(*, tg_id: int, file_id: str = "RECEIPT-PHOTO") -> Update:
    """Chek surati bilan xabar."""
    user = TgUser(id=tg_id, is_bot=False, first_name="Test", username=f"user{tg_id}")
    message = Message(
        message_id=9_001,
        date=datetime.now(UTC),
        chat=Chat(id=tg_id, type="private"),
        from_user=user,
        photo=[
            PhotoSize(file_id=file_id, file_unique_id="u1", width=800, height=600, file_size=1024)
        ],
    )
    return Update(update_id=9_002, message=message)


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


class TestStarsFlow:
    """Bir martalik invoice yo'li.

    Obuna standart holatda yoqilgan, shuning uchun bu yerda ataylab
    o'chiriladi: bu testlar aynan zaxira yo'lni tekshiradi.
    """

    @pytest.fixture(autouse=True)
    async def _one_off(self, container: Container) -> None:
        await container.settings.set("payments.stars_subscription", False)

    async def test_invoice_is_sent_with_configured_price(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("pro.price_stars", 300)
        await dispatcher.feed_update(bot, make_message("/pro", tg_id=USER))
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER))

        invoices = [m for m in telegram_state.sent if m.method == "sendInvoice"]
        assert invoices, "invoice yuborilmadi"
        assert invoices[-1].payload["currency"] == "XTR"
        assert "300" in str(invoices[-1].payload.get("prices", ""))

    async def test_invoice_carries_payment_id(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Payload'da to'lov identifikatori bo'lmasa, to'lovni bog'lab bo'lmaydi."""
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER))
        invoices = [m for m in telegram_state.sent if m.method == "sendInvoice"]
        assert str(invoices[-1].payload["payload"]).startswith("pro:")

    async def test_stars_disabled_blocks_invoice(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.methods_enabled", ["click"])
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER))
        assert not [m for m in telegram_state.sent if m.method == "sendInvoice"]


class TestP2PFlow:
    async def test_card_details_are_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 0000 1111 2222")
        await container.settings.set("payments.p2p_card_holder", "S. NARZULLAYEV")

        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        texts = _texts(telegram_state, USER)
        assert any("8600 0000 1111 2222" in text for text in texts)
        assert any("S. NARZULLAYEV" in text for text in texts)

    async def test_unconfigured_card_is_reported(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("sozlanmagan" in str(m.payload.get("text", "")) for m in answers)

    async def test_receipt_reaches_the_review_queue(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        await dispatcher.feed_update(bot, _make_photo_update(tg_id=USER))

        pending = await container.payments.pending_review()
        assert len(pending) == 1
        assert pending[0].receipt_file_id == "RECEIPT-PHOTO"
        assert any("Chek qabul qilindi" in t for t in _texts(telegram_state, USER))

    async def test_admin_is_notified_about_the_receipt(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Javob vaqti PRO konversiyasiga ta'sir qiladi — admin darhol bilishi kerak."""
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        await dispatcher.feed_update(bot, _make_photo_update(tg_id=USER))

        assert telegram_state.messages_to(BOOTSTRAP_ADMIN_ID), "admin xabardor qilinmadi"

    async def test_approval_activates_pro_and_notifies_user(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        await dispatcher.feed_update(bot, _make_photo_update(tg_id=USER))

        pending = await container.payments.pending_review()
        payment_id = pending[0].id
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_callback(f"pay:ok:{payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        user = await container.users.by_tg_id(USER)
        assert user is not None
        assert await container.users.is_pro(user.id) is True
        assert any("tasdiqlandi" in t for t in _texts(telegram_state, USER))

    async def test_rejection_leaves_user_free_and_notifies(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        await dispatcher.feed_update(bot, _make_photo_update(tg_id=USER))

        payment_id = (await container.payments.pending_review())[0].id
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_callback(f"pay:no:{payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        user = await container.users.by_tg_id(USER)
        assert user is not None
        assert await container.users.is_pro(user.id) is False
        assert any("rad etildi" in t for t in _texts(telegram_state, USER))

    async def test_non_admin_cannot_approve(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Oddiy foydalanuvchi o'z to'lovini tasdiqlab qo'ymasligi kerak."""
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        await dispatcher.feed_update(bot, _make_photo_update(tg_id=USER))

        payment_id = (await container.payments.pending_review())[0].id
        await dispatcher.feed_update(bot, make_callback(f"pay:ok:{payment_id}", tg_id=USER))

        user = await container.users.by_tg_id(USER)
        assert user is not None
        assert await container.users.is_pro(user.id) is False

    async def test_the_bot_still_works_while_a_receipt_is_pending(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Chek kutish holati boshqa hech narsani yutmasligi kerak.

        Ilgari u FILTRSIZ ro'yxatdan o'tgan edi: `/start`, `/tarix` va oddiy
        havola ham "chek suratini yuboring" javobini olardi va bot
        foydalanuvchi uchun butunlay ishlamay qolardi — chiqish yo'li yo'q.
        """
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/tarix", tg_id=USER))

        answers = _texts(telegram_state, USER)
        assert answers, "javob yo'q"
        assert not any("chek suratini" in a.lower() for a in answers), answers


class TestAdminQueue:
    async def test_empty_queue_is_reported(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        await dispatcher.feed_update(bot, make_callback("adm:payments", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any(
            "Kutilayotgan to'lov yo'q" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        )

    async def test_queue_lists_pending_payment(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        user = await container.users.get_or_create(USER)
        payment = await container.payments.create(
            user_id=user.id, provider=PaymentProvider.P2P_CARD
        )
        await container.payments.attach_receipt(payment.id, file_id="P")

        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        await dispatcher.feed_update(bot, make_callback("adm:payments", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any(f"#{payment.id}" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_non_admin_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("adm:payments", tg_id=USER))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("Ruxsat yo'q" in str(m.payload.get("text", "")) for m in answers)


class TestPaymentStatusTransitions:
    async def test_paid_payment_leaves_the_queue(self, container: Container) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        user = await container.users.get_or_create(USER)
        payment = await container.payments.create(
            user_id=user.id, provider=PaymentProvider.P2P_CARD
        )
        await container.payments.attach_receipt(payment.id, file_id="P")
        assert len(await container.payments.pending_review()) == 1

        await container.payments.approve(payment.id, admin_id=BOOTSTRAP_ADMIN_ID)
        assert await container.payments.pending_review() == []

    async def test_status_is_recorded(self, container: Container) -> None:
        user = await container.users.get_or_create(USER)
        payment = await container.payments.create(user_id=user.id, provider=PaymentProvider.STARS)
        approved = await container.payments.approve(payment.id, admin_id=1)
        assert approved.status == PaymentStatus.PAID


class TestStarsMoneyArrives:
    """Pul kelganda ishlaydigan kod.

    2026-09-05 gacha bu yo'l umuman sinalmagan edi: testlar invoice
    yuborishda to'xtardi. Ya'ni loyihadagi eng kam sinalgan kod — pul bilan
    ishlaydigani. Bu yerda haqiqiy pul kerak emas: Telegram to'lov tugagach
    `successful_payment` xabarini yuboradi, biz aynan o'shani beramiz.
    """

    @staticmethod
    async def _invoice_payload(
        dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState, tg_id: int
    ) -> str:
        """Invoice yuborib, undagi payload'ni qaytaradi."""
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=tg_id))
        # Standart yo'l — obuna havolasi; sozlama o'chirilganda `sendInvoice`.
        sent = [m for m in telegram_state.sent if m.method in ("createInvoiceLink", "sendInvoice")]
        assert sent, "invoice yuborilmadi"
        return str(sent[-1].payload["payload"])

    async def test_payment_grants_pro(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """To'lov kelgach foydalanuvchi haqiqatan PRO bo'lishi kerak."""
        payload = await self._invoice_payload(dispatcher, bot, telegram_state, USER)
        user = await container.users.by_tg_id(USER)
        assert user is not None
        assert await container.users.active_subscription(user.id) is None

        await dispatcher.feed_update(bot, make_successful_payment(tg_id=USER, payload=payload))

        subscription = await container.users.active_subscription(user.id)
        assert subscription is not None, "to'lov keldi, lekin PRO berilmadi"

    async def test_user_is_told_when_it_worked(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        payload = await self._invoice_payload(dispatcher, bot, telegram_state, USER + 1)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_successful_payment(tg_id=USER + 1, payload=payload))
        texts = " ".join(_texts(telegram_state, USER + 1))
        assert texts.strip(), "to'lovdan keyin foydalanuvchiga hech narsa aytilmadi"

    async def test_payment_is_marked_paid(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        payload = await self._invoice_payload(dispatcher, bot, telegram_state, USER + 2)
        payment_id = int(payload.split(":", 1)[1])

        await dispatcher.feed_update(bot, make_successful_payment(tg_id=USER + 2, payload=payload))
        # `PaymentService` da ID bo'yicha o'qish metodi yo'q (faqat
        # `by_external_id`), shuning uchun to'g'ridan-to'g'ri bazadan.
        async with container.session_factory() as session:
            payment = await session.get(Payment, payment_id)
        assert payment is not None
        assert payment.status == PaymentStatus.PAID

    async def test_unknown_payload_is_ignored(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Boshqa manbadan kelgan payload PRO bermasligi kerak."""
        await container.users.get_or_create(USER + 3)
        await dispatcher.feed_update(
            bot, make_successful_payment(tg_id=USER + 3, payload="sovga:1")
        )

        user = await container.users.by_tg_id(USER + 3)
        assert user is not None
        assert await container.users.active_subscription(user.id) is None

    async def test_corrupt_payload_does_not_crash(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """`pro:abc` — raqam emas. Handler yiqilmasligi kerak."""
        await container.users.get_or_create(USER + 4)
        await dispatcher.feed_update(
            bot, make_successful_payment(tg_id=USER + 4, payload="pro:abc")
        )

        user = await container.users.by_tg_id(USER + 4)
        assert user is not None
        assert await container.users.active_subscription(user.id) is None

    async def test_missing_payment_tells_the_user(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yo'q to'lov ID'si bilan kelsa — jim qolmaslik kerak."""
        await container.users.get_or_create(USER + 5)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_successful_payment(tg_id=USER + 5, payload="pro:999999")
        )
        assert _texts(telegram_state, USER + 5), "foydalanuvchiga xabar berilmadi"

    async def test_paying_twice_does_not_double_grant(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Telegram xabarni takrorlashi mumkin — obuna ikki marta uzaymasin."""
        payload = await self._invoice_payload(dispatcher, bot, telegram_state, USER + 6)
        user = await container.users.by_tg_id(USER + 6)
        assert user is not None

        await dispatcher.feed_update(bot, make_successful_payment(tg_id=USER + 6, payload=payload))
        first = await container.users.active_subscription(user.id)
        assert first is not None

        await dispatcher.feed_update(bot, make_successful_payment(tg_id=USER + 6, payload=payload))
        second = await container.users.active_subscription(user.id)
        assert second is not None
        assert second.expires_at == first.expires_at, "obuna ikki marta uzaytirildi"

    async def test_pre_checkout_is_answered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Javob bermaslik to'lovni bekor qiladi (Telegram 10 soniya kutadi)."""
        await dispatcher.feed_update(bot, make_pre_checkout(tg_id=USER + 7, payload="pro:1"))
        answers = [m for m in telegram_state.sent if m.method == "answerPreCheckoutQuery"]
        assert answers, "pre_checkout javobsiz qoldi"


class TestProScreenIsConcrete:
    """ "Cheksiz" so'zi yolg'iz turganda hech narsa aytmaydi.

    Foydalanuvchi hozir kuniga nechta olayotganini bilmaydi — taqqoslaydigan
    narsasi yo'q. Raqamlar sozlamadan olinadi, ya'ni admin limitni
    o'zgartirsa va'da yolg'onga aylanmaydi.
    """

    async def test_shows_the_real_numbers(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("limits.free_daily_downloads", 7)
        await container.settings.set("limits.pro_concurrent_jobs", 4)

        await dispatcher.feed_update(bot, make_message("/pro", tg_id=9_800_001))

        page = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(9_800_001)
        )
        assert "7" in page, f"bepul limit ko'rsatilmadi: {page[:200]}"
        assert "4" in page, "PRO parallel yuklash soni ko'rsatilmadi"

    async def test_unlimited_is_worded_not_zero(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """`pro_daily_downloads = 0` cheksiz degani — "0" deb ko'rsatilmasin."""
        await container.settings.set("limits.pro_daily_downloads", 0)

        await dispatcher.feed_update(bot, make_message("/pro", tg_id=9_800_002))

        page = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(9_800_002)
        )
        assert "cheksiz" in page, f"cheksizlik so'z bilan aytilmadi: {page[:200]}"
        assert "→ 0" not in page and "→ <b>0</b>" not in page


class TestSubscriptionConsent:
    """Takrorlanuvchi to'lov bosishdan **oldin** aytilishi kerak.

    Jonli tekshiruvda tugma "Stars bilan to'lash" deb turib, bosgandan keyin
    har oylik majburiyat taklif qilardi — bu rozilikni buzadi.
    """

    async def test_screen_says_it_renews(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/pro", tg_id=USER + 60))
        page = " ".join(_texts(telegram_state, USER + 60))
        assert "uzayadi" in page, "obuna takrorlanishi aytilmadi"

    async def test_button_offers_a_subscription_not_a_payment(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/pro", tg_id=USER + 61))
        buttons = [
            b["text"]
            for m in telegram_state.sent
            if m.method == "sendMessage" and m.payload.get("reply_markup")
            for row in json.loads(str(m.payload["reply_markup"]))["inline_keyboard"]
            for b in row
        ]
        assert any("obuna" in b.lower() for b in buttons), f"tugma obunani aytmadi: {buttons}"

    async def test_one_off_mode_keeps_the_plain_wording(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        await container.settings.set("payments.stars_subscription", False)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/pro", tg_id=USER + 62))
        page = " ".join(_texts(telegram_state, USER + 62))
        assert "uzayadi" not in page, "bir martalik to'lov uzayadi deb aytilmasligi kerak"


class TestRefund:
    """Pulni qaytarish.

    `refundStarPayment` faqat `telegram_payment_charge_id` bilan ishlaydi va
    Telegram uni **faqat bir marta**, to'lov kelganda beradi. Saqlanmasa,
    o'sha sotuv abadiy qaytarilmaydigan bo'lib qoladi — shuning uchun
    saqlanishi alohida tekshiriladi.
    """

    @staticmethod
    async def _paid(
        dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState, tg_id: int
    ) -> int:
        """To'liq to'langan PRO to'lovini yaratadi va uning ID'sini qaytaradi."""
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=tg_id))
        sent = [m for m in telegram_state.sent if m.method in ("createInvoiceLink", "sendInvoice")]
        payload = str(sent[-1].payload["payload"])
        await dispatcher.feed_update(bot, make_successful_payment(tg_id=tg_id, payload=payload))
        return int(payload.split(":", 1)[1])

    async def test_charge_id_is_stored(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Charge id saqlanmasa qaytarish keyinchalik umuman mumkin emas."""
        payment_id = await self._paid(dispatcher, bot, telegram_state, USER + 40)

        async with container.session_factory() as session:
            payment = await session.get(Payment, payment_id)
        assert payment is not None
        assert payment.charge_id == "test-charge", "charge_id saqlanmadi"

    async def test_refund_returns_stars_and_cancels_pro(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        payment_id = await self._paid(dispatcher, bot, telegram_state, USER + 41)
        user = await container.users.by_tg_id(USER + 41)
        assert user is not None
        assert await container.users.active_subscription(user.id) is not None
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/qaytarish {payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        refunds = [m for m in telegram_state.sent if m.method == "refundStarPayment"]
        assert refunds, "Telegram'ga qaytarish so'rovi yuborilmadi"
        assert refunds[-1].payload["telegram_payment_charge_id"] == "test-charge"

        async with container.session_factory() as session:
            payment = await session.get(Payment, payment_id)
        assert payment is not None
        assert payment.status == PaymentStatus.REFUNDED
        assert await container.users.active_subscription(user.id) is None, "PRO bekor qilinmadi"

    async def test_refunding_a_subscription_stops_it_charging_again(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Pulni qaytarib obunani qoldirish mijozdan yana pul yechardi."""
        tg_id = USER + 44
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=tg_id))
        links = [m for m in telegram_state.sent if m.method == "createInvoiceLink"]
        payload = str(links[-1].payload["payload"])
        await dispatcher.feed_update(
            bot,
            make_successful_payment(
                tg_id=tg_id, payload=payload, is_recurring=True, is_first_recurring=True
            ),
        )
        telegram_state.sent.clear()

        payment_id = int(payload.split(":", 1)[1])
        await dispatcher.feed_update(
            bot, make_message(f"/qaytarish {payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        cancels = [m for m in telegram_state.sent if m.method == "editUserStarSubscription"]
        assert cancels, "obuna to'xtatilmadi — keyingi oy yana pul yechilardi"
        assert cancels[-1].payload["is_canceled"] in (True, "true", "True")
        assert [m for m in telegram_state.sent if m.method == "refundStarPayment"]

    async def test_one_off_payment_is_not_cancelled_as_a_subscription(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Bir martalik to'lovda to'xtatadigan obuna yo'q."""
        await container.settings.set("payments.stars_subscription", False)
        payment_id = await self._paid(dispatcher, bot, telegram_state, USER + 45)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/qaytarish {payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert not [m for m in telegram_state.sent if m.method == "editUserStarSubscription"]
        assert [m for m in telegram_state.sent if m.method == "refundStarPayment"]

    async def test_failed_cancel_leaves_the_money_alone(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """To'xtatib bo'lmasa pul qaytarilmasligi kerak.

        Aks holda mijozga puli qaytib, keyingi oy yana hisob qo'yilardi —
        kutilmagan to'lov eng yomon natija.
        """
        tg_id = USER + 46
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=tg_id))
        links = [m for m in telegram_state.sent if m.method == "createInvoiceLink"]
        payload = str(links[-1].payload["payload"])
        await dispatcher.feed_update(
            bot,
            make_successful_payment(
                tg_id=tg_id, payload=payload, is_recurring=True, is_first_recurring=True
            ),
        )
        telegram_state.sent.clear()
        telegram_state.fail("editUserStarSubscription", 400, "Bad Request: cannot cancel")

        payment_id = int(payload.split(":", 1)[1])
        await dispatcher.feed_update(
            bot, make_message(f"/qaytarish {payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        assert not [m for m in telegram_state.sent if m.method == "refundStarPayment"]
        async with container.session_factory() as session:
            payment = await session.get(Payment, payment_id)
        assert payment is not None
        assert payment.status == PaymentStatus.PAID, "holat o'zgarmasligi kerak"

    async def test_payment_without_charge_id_is_refused(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Eski to'lovlarda charge id yo'q — bot buni aytishi kerak, urinmasligi."""
        payment_id = await self._paid(dispatcher, bot, telegram_state, USER + 42)
        async with container.session_factory() as session:
            payment = await session.get(Payment, payment_id)
            assert payment is not None
            payment.charge_id = None
            await session.commit()
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/qaytarish {payment_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        assert not [m for m in telegram_state.sent if m.method == "refundStarPayment"]
        assert "qaytarilmaydi" in " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_usage_is_shown_without_an_id(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Argumentsiz chaqiruv ko'rsatma berishi kerak.

        Ko'rsatma matni `<code>` ishlatadi, ya'ni bu test `parse_mode`
        berilganini ham tekshiradi: test serveri teg bo'lib `parse_mode`
        bo'lmasa yiqiladi.
        """
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message("/qaytarish", tg_id=BOOTSTRAP_ADMIN_ID))

        texts = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))
        assert "/qaytarish" in texts, "ko'rsatma berilmadi"

    async def test_non_admin_cannot_refund(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        payment_id = await self._paid(dispatcher, bot, telegram_state, USER + 43)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(f"/qaytarish {payment_id}", tg_id=USER + 43))
        assert not [m for m in telegram_state.sent if m.method == "refundStarPayment"]


class TestStarsSubscription:
    """Takrorlanuvchi Stars obunasi.

    Ilgari PRO har oy foydalanuvchining faol harakatiga bog'liq edi, ya'ni
    churn standart holat edi. Obuna buni teskarisiga o'giradi.
    """

    async def test_subscription_link_is_offered(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER + 50))

        links = [m for m in telegram_state.sent if m.method == "createInvoiceLink"]
        assert links, "obuna havolasi yaratilmadi"
        assert int(links[-1].payload["subscription_period"]) == 2_592_000, "davr 30 kun kerak"
        assert not [m for m in telegram_state.sent if m.method == "sendInvoice"]

    async def test_non_monthly_duration_falls_back_to_one_off(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Telegram faqat 30 kunni qabul qiladi.

        Admin muddatni o'zgartirsa, obuna har oy pul yechib boshqa muddat
        berardi — bu jimgina noto'g'ri hisob bo'lardi.
        """
        await container.settings.set("pro.duration_days", 7)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER + 51))

        assert not [m for m in telegram_state.sent if m.method == "createInvoiceLink"]
        assert [m for m in telegram_state.sent if m.method == "sendInvoice"], (
            "zaxira yo'l ishlamadi"
        )

    async def test_setting_off_falls_back_to_one_off(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.stars_subscription", False)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER + 52))
        assert [m for m in telegram_state.sent if m.method == "sendInvoice"]

    async def test_disabling_stars_blocks_the_link_too(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Usul o'chirilsa **ikkala** yo'l ham yopilishi kerak.

        Tekshiruv obuna tarmog'idan oldin turadi; u keyinroq ko'chsa, admin
        Stars'ni o'chirgan holda obuna sotilaverardi.
        """
        await container.settings.set("payments.methods_enabled", ["click"])
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=USER + 54))
        assert not [
            m for m in telegram_state.sent if m.method in ("createInvoiceLink", "sendInvoice")
        ]

    async def test_renewal_extends_pro_without_reusing_the_first_payment(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yangilanishda Telegram birinchi invoice payload'ini qaytaradi.

        Shuning uchun uni oddiy yo'lga yuborish "allaqachon to'langan"
        xatosini berib, daromadni yozmasdan qoldirardi.
        """
        tg_id = USER + 53
        await dispatcher.feed_update(bot, make_callback("pro:stars", tg_id=tg_id))
        links = [m for m in telegram_state.sent if m.method == "createInvoiceLink"]
        payload = str(links[-1].payload["payload"])

        await dispatcher.feed_update(
            bot,
            make_successful_payment(
                tg_id=tg_id, payload=payload, is_recurring=True, is_first_recurring=True
            ),
        )
        user = await container.users.by_tg_id(tg_id)
        assert user is not None
        first = await container.users.active_subscription(user.id)
        assert first is not None, "birinchi to'lov PRO bermadi"

        await dispatcher.feed_update(
            bot,
            make_successful_payment(
                tg_id=tg_id,
                payload=payload,
                charge_id="renewal-charge",
                is_recurring=True,
                is_first_recurring=False,
            ),
        )

        extended = await container.users.active_subscription(user.id)
        assert extended is not None
        assert extended.expires_at > first.expires_at, "yangilanish muddatni uzaytirmadi"

        async with container.session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Payment).where(
                            Payment.user_id == user.id,
                            Payment.status == PaymentStatus.PAID,
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert len(rows) == 2, "yangilanish alohida daromad yozuvi bo'lishi kerak"
        assert {r.charge_id for r in rows} == {"test-charge", "renewal-charge"}
