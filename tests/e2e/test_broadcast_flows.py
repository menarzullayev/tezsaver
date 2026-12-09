"""Reklama tarqatish oqimi admin nuqtai nazaridan."""

from __future__ import annotations

import asyncio

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.conftest import BOOTSTRAP_ADMIN_ID, wait_for
from tests.support.factories import grant_pro
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_broadcast_command, make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER_A = 950_005
USER_B = 950_006


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


def _campaign_finished(state: TelegramState, chat_id: int) -> bool:
    """Hisobot yuborilgach kampaniya (fon task) tugagan — teardown DROP bilan to'qnashmaydi."""
    return any("yakunlandi" in t.lower() for t in _texts(state, chat_id))


async def _register(dispatcher: Dispatcher, bot: Bot, *tg_ids: int) -> None:
    """Foydalanuvchilarni bazaga kiritadi."""
    for tg_id in tg_ids:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=tg_id))


class TestBroadcastCommand:
    async def test_menu_shown_without_text(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/reklama", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any(
            "Reklama markazi" in t or "Broadcast hub" in t or "Yangi tarqatish" in t
            for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        )

    async def test_non_admin_is_denied(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/reklama Salom", tg_id=USER_A))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER_A))

    async def test_disabled_ads_block_the_command(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("ads.enabled", False)
        await dispatcher.feed_update(bot, make_message("/reklama Salom", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("o'chirilgan" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_message_reaches_registered_users(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message("/reklama Yangi funksiya!", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        async def both_received() -> bool:
            return all(
                any("Yangi funksiya!" in t for t in _texts(telegram_state, tg_id))
                for tg_id in (USER_A, USER_B)
            )

        assert await wait_for(both_received, limit=10.0), "reklama yetib bormadi"
        assert await wait_for(
            lambda: _campaign_finished(telegram_state, BOOTSTRAP_ADMIN_ID), limit=10.0
        ), "kampaniya tugamadi"

    async def test_custom_emoji_survives_broadcast(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Premium picker emojisi entity sifatida tarqalishi kerak."""
        eyes_id = "5424885441100782420"
        await _register(dispatcher, bot, USER_A)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot,
            make_broadcast_command(
                "Xabar matni 👀",
                tg_id=BOOTSTRAP_ADMIN_ID,
                custom_emoji=(21, eyes_id),
            ),
        )

        async def delivered() -> bool:
            for message in telegram_state.messages_to(USER_A):
                if message.method != "sendMessage":
                    continue
                body = str(message.payload.get("text") or "")
                if "Xabar matni" in body and eyes_id in body:
                    return True
            return False

        assert await wait_for(delivered, limit=10.0), "custom emoji yo'qolgan"
        assert await wait_for(
            lambda: _campaign_finished(telegram_state, BOOTSTRAP_ADMIN_ID), limit=10.0
        ), "kampaniya tugamadi"

    async def test_admin_gets_a_summary(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/reklama Xabar", tg_id=BOOTSTRAP_ADMIN_ID))

        async def summary_arrived() -> bool:
            return any(
                "yakunlandi" in t.lower() for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
            )

        assert await wait_for(summary_arrived, limit=10.0), "hisobot kelmadi"

    async def test_pro_user_is_not_reached(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """PRO — reklamasiz, bu ular to'layotgan narsaning bir qismi."""
        await _register(dispatcher, bot, USER_A, USER_B)
        pro_user = await container.users.by_tg_id(USER_A)
        assert pro_user is not None
        await grant_pro(container.session_factory, user_id=pro_user.id)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message("/reklama Chegirma", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        async def free_user_received() -> bool:
            return any("Chegirma" in t for t in _texts(telegram_state, USER_B))

        assert await wait_for(free_user_received, limit=10.0)
        await asyncio.sleep(0.2)
        assert not any("Chegirma" in t for t in _texts(telegram_state, USER_A))

    async def test_blocked_user_is_recorded(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.block_bot(USER_A)

        await dispatcher.feed_update(bot, make_message("/reklama Xabar", tg_id=BOOTSTRAP_ADMIN_ID))

        async def user_marked() -> bool:
            user = await container.users.by_tg_id(USER_A)
            return user is not None and user.is_blocked

        assert await wait_for(user_marked, limit=10.0), "bloklagan foydalanuvchi belgilanmadi"


class TestAudienceButton:
    async def test_panel_shows_audience_size(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await _register(dispatcher, bot, USER_A, USER_B)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("adm:broadcast", tg_id=BOOTSTRAP_ADMIN_ID))

        expected = len(await container.broadcast.audience())
        assert expected >= 2

        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any(str(expected) in t for t in texts)
        assert any("Reklama markazi" in t or "Broadcast" in t for t in texts)

    async def test_non_admin_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("adm:broadcast", tg_id=USER_A))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("Ruxsat yo'q" in str(m.payload.get("text", "")) for m in answers)


class TestAdminCommands:
    """Tarqatmani boshqaruvchi buyruqlar.

    Ular admin panelidan tashqarida, to'g'ridan-to'g'ri chaqiriladi — ya'ni
    yiqilsa faqat logda ko'rinadi. Har biri kamida bir marta bosilishi kerak.
    """

    @staticmethod
    async def _campaign(container: Container) -> int:
        campaign = await container.broadcast.campaigns.create(
            created_by_tg_id=BOOTSTRAP_ADMIN_ID, content_text="sinov"
        )
        return campaign.id

    @pytest.mark.parametrize(
        "command",
        [
            "/reklama_status",
            "/reklama_pause",
            "/reklama_resume",
            "/reklama_stop",
            "/reklama_stat",
            "/reklama_export",
            "/reklama_schedule",
            "/reklama_draft",
            "/reklama_api",
        ],
    )
    async def test_non_admin_is_refused(
        self, command: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Tarqatma boshqaruvi adminga tegishli — begona odam yeta olmasin."""
        tg_id = 953_100 + len(command)
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message(command, tg_id=tg_id))

        page = " ".join(_texts(telegram_state, tg_id))
        assert "ruxsat" in page.lower() or not page.strip(), page

    @pytest.mark.parametrize(
        "command", ["/reklama_status", "/reklama_stat", "/reklama_export", "/reklama_schedule"]
    )
    async def test_admin_gets_an_answer(
        self, command: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Argumentsiz chaqiruv ham javob berishi kerak — jim qolmasin."""
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message(command, tg_id=BOOTSTRAP_ADMIN_ID))

        assert _texts(telegram_state, BOOTSTRAP_ADMIN_ID), f"{command}: javob yo'q"

    async def test_stat_reports_a_real_campaign(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        campaign_id = await self._campaign(container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/reklama_stat {campaign_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert _texts(telegram_state, BOOTSTRAP_ADMIN_ID)

    async def test_export_sends_a_file(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """CSV hisobot — homiy yoki hisobot uchun yagona chiqish yo'li."""
        campaign_id = await self._campaign(container)
        telegram_state.sent.clear()

        await dispatcher.feed_update(
            bot, make_message(f"/reklama_export {campaign_id}", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert [m for m in telegram_state.sent if m.method == "sendDocument"], "fayl yuborilmadi"

    async def test_unknown_campaign_does_not_crash(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        for command in ("/reklama_stat 999999", "/reklama_export 999999", "/reklama_stop 999999"):
            await dispatcher.feed_update(bot, make_message(command, tg_id=BOOTSTRAP_ADMIN_ID))
        assert _texts(telegram_state, BOOTSTRAP_ADMIN_ID)


class TestUserOptOut:
    async def test_stop_ads_is_available_to_everyone(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Reklamadan chiqish admin huquqi emas — bu foydalanuvchi haqqi."""
        tg_id = 953_300
        await container.users.get_or_create(tg_id)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/stop_ads", tg_id=tg_id))
        assert _texts(telegram_state, tg_id), "javob berilmadi"

        user = await container.users.by_tg_id(tg_id)
        assert user is not None
        assert user.ads_opt_out is True


class TestWizardNavigation:
    """`bc:*` tugmalari — admin panelidagi vizard.

    Har bir tugma bosilishi kerak: callback handler yiqilsa foydalanuvchi
    faqat "soatcha" ko'radi, xato esa logga tushadi.
    """

    @pytest.mark.parametrize(
        "data",
        [
            "bc:menu",
            "bc:new",
            "bc:view:camps",
            "bc:view:drafts",
            "bc:view:stats",
            "bc:view:help",
            "bc:act:cancel",
        ],
    )
    async def test_every_menu_button_answers(
        self, data: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback(data, tg_id=BOOTSTRAP_ADMIN_ID))

        assert [m for m in telegram_state.sent if m.method == "answerCallbackQuery"], (
            f"{data}: callback javobsiz qoldi"
        )

    @pytest.mark.parametrize("data", ["bc:menu", "bc:new", "bc:view:camps", "bc:view:stats"])
    async def test_non_admin_is_refused(
        self, data: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback(data, tg_id=954_000))

        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert answers, "javob berilmadi"
        assert any(a.payload.get("show_alert") for a in answers), "ogohlantirish ko'rsatilmadi"

    @pytest.mark.parametrize(
        "data", ["bc:seg:all", "bc:seg:pro", "bc:seg:uz", "bc:seg:ru", "bc:seg:en"]
    )
    async def test_segment_pickers_answer(
        self, data: str, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("bc:new", tg_id=BOOTSTRAP_ADMIN_ID))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(data, tg_id=BOOTSTRAP_ADMIN_ID))
        assert [m for m in telegram_state.sent if m.method == "answerCallbackQuery"], data

    async def test_disabled_ads_block_the_wizard(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Sozlama o'chiq bo'lsa vizard ochilmasligi kerak."""
        await container.settings.set("ads.enabled", False)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback("bc:new", tg_id=BOOTSTRAP_ADMIN_ID))
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any(a.payload.get("show_alert") for a in answers), "ogohlantirish yo'q"

    async def test_unknown_callback_is_answered(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Eski xabardagi tugma bosilsa ham soatcha qotib qolmasligi kerak."""
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback("bc:yoq_bunday", tg_id=BOOTSTRAP_ADMIN_ID))

        assert [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]


@pytest.mark.e2e
@pytest.mark.requires_redis
class TestScheduleUsesTheAdminTimezone:
    """Admin kiritgan vaqt uning mintaqasida o'qilishi kerak.

    2026-09-10 jonli sinovda topildi: `/reklama_schedule` kiritilgan
    vaqtni UTC deb muhrlardi, admin esa Toshkent vaqtini yozadi.
    Natijada kampaniya besh soat kech ketardi — va admin buni faqat
    belgilangan vaqtda hech narsa ketmaganida bilardi.

    Sokin soatlar `ads.default_timezone` ni allaqachon hisobga oladi,
    ya'ni bitta tizimda ikki xil qoida bor edi.
    """

    async def test_local_time_is_converted_to_utc(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
    ) -> None:
        from sqlalchemy import select

        from app.modules.broadcast.infrastructure.model import BroadcastCampaign

        await container.settings.set("ads.default_timezone", "Asia/Tashkent")
        await dispatcher.feed_update(
            bot,
            make_message(
                "/reklama_schedule 2031-05-04 12:00 Kelajakdagi xabar",
                tg_id=BOOTSTRAP_ADMIN_ID,
            ),
        )

        async with container.session_factory() as session:
            campaign = (
                (await session.execute(select(BroadcastCampaign).order_by(BroadcastCampaign.id)))
                .scalars()
                .all()[-1]
            )

        stored = campaign.scheduled_at
        assert stored is not None
        # Toshkent UTC+5: mahalliy 12:00 → 07:00 UTC.
        assert (stored.hour, stored.minute) == (7, 0), f"mahalliy vaqt UTC ga o'girilmadi: {stored}"
