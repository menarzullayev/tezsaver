"""To'lov oqimlari boshidan oxirigacha.

Stars invoice haqiqiy `sendInvoice` chaqiruvi orqali test serveriga boradi;
P2P oqimi esa chek suratidan admin tasdig'igacha to'liq kuzatiladi.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, PhotoSize, Update
from aiogram.types import User as TgUser

from app.core.container import Container
from app.models.payment import PaymentProvider, PaymentStatus
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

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

    async def test_non_photo_message_is_asked_again(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1111")
        await dispatcher.feed_update(bot, make_callback("pro:p2p", tg_id=USER))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("to'ladim", tg_id=USER))
        assert any("chek suratini" in t.lower() for t in _texts(telegram_state, USER))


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
