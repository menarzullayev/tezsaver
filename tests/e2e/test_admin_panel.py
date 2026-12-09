"""Admin panel — barcha sozlamalarni Telegram orqali boshqarish.

Bu loyihaning markaziy talabi: hech qanday qiymat kodda qattiq yozilmagan,
hammasi ish vaqtida o'zgartiriladi. Shuning uchun panel to'liq kuzatiladi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.settings.domain.registry import CATEGORIES, REGISTRY, get_spec
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 940_004


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


def _callbacks(state: TelegramState, chat_id: int) -> set[str]:
    """Oxirgi xabardagi barcha callback_data qiymatlari."""
    found: set[str] = set()
    for message in state.messages_to(chat_id):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        for row in data.get("inline_keyboard", []):
            for button in row:
                if callback := button.get("callback_data"):
                    found.add(callback)
    return found


def _labels(state: TelegramState, chat_id: int) -> list[str]:
    """Oxirgi xabardagi barcha tugma YORLIQLARI.

    Qiymatlar 2026-09-10 dan boshlab xabar matnida emas, tugmada
    ko'rsatiladi — ya'ni maxfiylik tekshiruvi ham shu yerga qaraydi.
    """
    found: list[str] = []
    for message in state.messages_to(chat_id):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        for row in data.get("inline_keyboard", []):
            found += [str(button.get("text", "")) for button in row]
    return found


class TestAccess:
    async def test_admin_opens_the_panel(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("Admin" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_regular_user_is_denied(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=USER))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))

    async def test_runtime_admin_gets_access(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin qo'shish uchun qayta deploy kerak bo'lmasligi kerak."""
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=USER))
        assert any("Ruxsat yo'q" in t for t in _texts(telegram_state, USER))

        await container.settings.set("service.admin_ids", [USER])
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/admin", tg_id=USER))
        assert any("Admin" in t for t in _texts(telegram_state, USER))

    async def test_non_admin_cannot_change_settings_via_callback(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Callback'ni qo'lda yuborish ham ish bermasligi kerak."""
        await dispatcher.feed_update(bot, make_callback("adm:set:gate.slots:1", tg_id=USER))
        assert await container.settings.get("gate.slots") == get_spec("gate.slots").default


class TestNavigation:
    async def test_categories_are_listed(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Toifalar reyestrdan olinadi — qo'lda yozilgan ro'yxat emas."""
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        await dispatcher.feed_update(bot, make_callback("adm:cats", tg_id=BOOTSTRAP_ADMIN_ID))

        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        for category in CATEGORIES:
            assert f"adm:cat:{category}" in callbacks, f"{category} toifasi yo'q"

    @pytest.mark.parametrize("category", CATEGORIES)
    async def test_every_category_opens(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
        category: str,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback(f"adm:cat:{category}", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert any(category in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_every_setting_is_reachable(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Reyestrdagi har bir kalit panelda tugma sifatida bo'lishi shart."""
        reachable: set[str] = set()
        for category in CATEGORIES:
            telegram_state.sent.clear()
            await dispatcher.feed_update(
                bot, make_callback(f"adm:cat:{category}", tg_id=BOOTSTRAP_ADMIN_ID)
            )
            for callback in _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID):
                if callback.startswith("adm:key:"):
                    reachable.add(callback.removeprefix("adm:key:"))

        missing = set(REGISTRY) - reachable
        assert not missing, f"panelda ko'rinmaydigan sozlamalar: {sorted(missing)}"

    async def test_setting_page_shows_value_and_default(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:key:gate.slots", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("gate.slots" in t for t in texts)
        assert any("Standart" in t for t in texts)

    async def test_back_returns_to_the_panel(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("adm:cats", tg_id=BOOTSTRAP_ADMIN_ID))
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback("adm:panel", tg_id=BOOTSTRAP_ADMIN_ID))
        assert any("Admin" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))


class TestEditingViaButtons:
    async def test_boolean_is_toggled(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:set:cache.enabled:false", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get("cache.enabled") is False

        await dispatcher.feed_update(
            bot, make_callback("adm:set:cache.enabled:true", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get("cache.enabled") is True

    async def test_choice_is_applied(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:set:ui.default_language:ru", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get("ui.default_language") == "ru"

    async def test_invalid_choice_is_refused(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:set:ui.default_language:de", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get("ui.default_language") == "uz"
        answers = [m for m in telegram_state.sent if m.method == "answerCallbackQuery"]
        assert any("noto'g'ri" in str(m.payload.get("text", "")).lower() for m in answers)


class TestEditingViaText:
    async def test_number_is_saved(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:edit:limits.free_daily_downloads", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("25", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get("limits.free_daily_downloads") == 25

    async def test_list_is_saved(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:edit:platforms.enabled", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("youtube, tiktok", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get("platforms.enabled") == ["youtube", "tiktok"]

    async def test_out_of_range_value_is_refused(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:edit:gate.slots", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_message("999", tg_id=BOOTSTRAP_ADMIN_ID))

        assert await container.settings.get("gate.slots") == 3
        assert any("noto'g'ri" in t.lower() for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_text_input_only_applies_to_the_chosen_key(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Holat tozalangach, keyingi xabar sozlamaga aylanmasligi kerak."""
        await dispatcher.feed_update(
            bot, make_callback("adm:edit:gate.slots", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("2", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get("gate.slots") == 2

        await dispatcher.feed_update(bot, make_message("5", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get("gate.slots") == 2, "holat tozalanmagan"


class TestReset:
    async def test_setting_returns_to_default(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 1)
        await dispatcher.feed_update(
            bot, make_callback("adm:reset:gate.slots", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get("gate.slots") == get_spec("gate.slots").default

    async def test_non_admin_cannot_reset(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 1)
        await dispatcher.feed_update(bot, make_callback("adm:reset:gate.slots", tg_id=USER))
        assert await container.settings.get("gate.slots") == 1


class TestSecrets:
    async def test_secret_value_is_masked_in_the_list(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.p2p_card_number", "8600 1234 5678 9012")
        await dispatcher.feed_update(
            bot, make_callback("adm:cat:payments", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        shown = _texts(telegram_state, BOOTSTRAP_ADMIN_ID) + _labels(
            telegram_state, BOOTSTRAP_ADMIN_ID
        )
        assert not any("8600 1234" in t for t in shown), "maxfiy qiymat ochiq ko'rsatildi"
        assert any("••••" in t for t in shown), "niqob ko'rinmadi"

    async def test_secret_page_hides_the_value(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.click_secret", "MAXFIY-KALIT")
        await dispatcher.feed_update(
            bot, make_callback("adm:key:payments.click_secret", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert not any("MAXFIY-KALIT" in t for t in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_secret_can_still_be_written(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yozish mumkin, o'qish yo'q."""
        await dispatcher.feed_update(
            bot, make_callback("adm:edit:payments.click_secret", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("YANGI-KALIT", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get("payments.click_secret") == "YANGI-KALIT"


class TestLiveEffect:
    """O'zgartirish darhol kuchga kirishi kerak — qayta ishga tushirmasdan."""

    async def test_maintenance_takes_effect_immediately(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        assert not any("texnik" in t.lower() for t in _texts(telegram_state, USER))

        await dispatcher.feed_update(
            bot, make_callback("adm:set:service.maintenance_mode:true", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message("/start", tg_id=USER))
        assert any("texnik ishlar" in t.lower() for t in _texts(telegram_state, USER))

    async def test_platform_removal_takes_effect_immediately(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        reel = "https://www.instagram.com/reel/DcyToM_IdCv/"
        # Preferred sifat — picker o'tkazib yuboriladi, video darhol keladi.
        await container.users.get_or_create(USER)
        await container.users.set_quality(USER, "720p")

        await dispatcher.feed_update(bot, make_message(reel, tg_id=USER))
        assert [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

        await dispatcher.feed_update(
            bot, make_callback("adm:edit:platforms.enabled", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("youtube", tg_id=BOOTSTRAP_ADMIN_ID))
        await container.settings.set("limits.rate_limit_seconds", 0.0)
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_message(reel, tg_id=USER))
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_stats_page_answers_the_business_questions(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Ekran kesh raqamlaridan ko'ra muhimroq savollarga javob berishi kerak.

        Homiyga sotayotganda so'raladigan savol "kesh hit nisbati" emas,
        "nechta odam ishlatadi va kuniga nechta yuklash bo'ladi".
        """
        await container.cache.store(platform="vk", media_id="stat", quality="720p", file_id="X")
        await container.cache.lookup("vk", "stat", "720p")

        await dispatcher.feed_update(bot, make_callback("adm:stats", tg_id=BOOTSTRAP_ADMIN_ID))
        page = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))

        for expected in ("Foydalanuvchilar", "Yuklashlar", "Daromad", "Kuniga", "Kesh"):
            assert expected in page, f"panelda yo'q: {expected}"

    async def test_stats_page_survives_a_failing_star_balance(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Telegram balansni bermasa ham panel ochilishi kerak."""
        telegram_state.fail("getMyStarBalance", code=400, description="Bad Request")

        await dispatcher.feed_update(bot, make_callback("adm:stats", tg_id=BOOTSTRAP_ADMIN_ID))
        page = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))

        assert "Daromad" in page, "balans xatosi butun panelni yiqitdi"


class TestSalesNumbers:
    """Panel homiy bilan gaplashish uchun kerakli raqamlarni bersin."""

    async def test_shows_audience_and_conversion(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.gate.count_shown()
        await container.gate.count_shown()
        await container.gate.count_passed()

        await dispatcher.feed_update(bot, make_callback("adm:stats", tg_id=BOOTSTRAP_ADMIN_ID))
        page = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))

        assert "Homiy gate" in page
        assert "50%" in page, f"konversiya hisoblanmadi: {page[-300:]}"
        assert "Auditoriya" in page

    async def test_says_so_when_the_gate_was_never_shown(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """0 homiy bilan gate ko'rsatilmaydi — bo'linma nolga bo'lmasin."""
        await dispatcher.feed_update(bot, make_callback("adm:stats", tg_id=BOOTSTRAP_ADMIN_ID))
        page = " ".join(_texts(telegram_state, BOOTSTRAP_ADMIN_ID))

        assert "Hali ko'rsatilmagan" in page


class TestOneTapBool:
    """Mantiqiy sozlama ro'yxatning o'zida o'giriladi.

    Ilgari buning uchun to'rt bosish kerak edi: toifa → kalit → Ha/Yo'q →
    orqaga. 16 ta mantiqiy sozlama bor, ya'ni bu eng ko'p takrorlanadigan
    amal.
    """

    async def test_flip_changes_the_value_without_leaving_the_list(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        before = await container.settings.get_bool("cache.enabled")

        await dispatcher.feed_update(
            bot, make_callback("adm:flip:cache.enabled", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        assert await container.settings.get_bool("cache.enabled") is not before
        # Ekran o'sha toifada qoladi — qo'shni sozlamalar hamon ko'rinadi.
        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert "adm:flip:cache.enabled" in callbacks
        assert "adm:key:cache.ttl_days" in callbacks

    async def test_every_bool_has_a_flip_button(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        flippable: set[str] = set()
        for category in CATEGORIES:
            telegram_state.sent.clear()
            await dispatcher.feed_update(
                bot, make_callback(f"adm:cat:{category}", tg_id=BOOTSTRAP_ADMIN_ID)
            )
            for callback in _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID):
                if callback.startswith("adm:flip:"):
                    flippable.add(callback.removeprefix("adm:flip:"))

        expected = {k for k, s in REGISTRY.items() if s.type == "bool" and not s.secret}
        assert flippable == expected

    async def test_a_regular_user_cannot_flip(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        before = await container.settings.get_bool("cache.enabled")
        await dispatcher.feed_update(bot, make_callback("adm:flip:cache.enabled", tg_id=USER))
        assert await container.settings.get_bool("cache.enabled") is before


class TestStepper:
    """Butun sonni tugma bilan surish — mobil klaviatura ochilmaydi."""

    async def test_plus_and_minus_move_the_value(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 5)

        await dispatcher.feed_update(
            bot, make_callback("adm:step:gate.slots:1", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get_int("gate.slots") == 6

        await dispatcher.feed_update(
            bot, make_callback("adm:step:gate.slots:-1", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        assert await container.settings.get_int("gate.slots") == 5

    async def test_the_value_is_clamped_to_the_declared_range(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """`gate.slots` oralig'i 1…10 — 10 dan oshirib bo'lmasligi kerak."""
        await container.settings.set("gate.slots", 10)

        await dispatcher.feed_update(
            bot, make_callback("adm:step:gate.slots:1", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        assert await container.settings.get_int("gate.slots") == 10

    async def test_open_ended_settings_get_no_stepper(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Matnli sozlamada `- / +` ma'nosiz — tugma ham bo'lmasligi kerak."""
        await dispatcher.feed_update(
            bot, make_callback("adm:key:legal.privacy_url", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert not [c for c in callbacks if c.startswith("adm:step:")]


class TestChangedScreen:
    """ "O'zgartirilganlar" — 85 sozlamadan qaysilari standartdan farq qiladi."""

    async def test_an_overridden_setting_is_listed(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 7)

        await dispatcher.feed_update(bot, make_callback("adm:changed", tg_id=BOOTSTRAP_ADMIN_ID))

        texts = _texts(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert any("gate.slots" in text for text in texts), texts
        assert "adm:key:gate.slots" in _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)

    async def test_a_default_setting_is_not_listed(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("gate.slots", 7)
        await container.settings.reset("gate.slots")

        await dispatcher.feed_update(bot, make_callback("adm:changed", tg_id=BOOTSTRAP_ADMIN_ID))

        assert not any("gate.slots" in text for text in _texts(telegram_state, BOOTSTRAP_ADMIN_ID))

    async def test_the_screen_is_reachable_from_the_category_list(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("adm:cats", tg_id=BOOTSTRAP_ADMIN_ID))
        assert "adm:changed" in _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)


class TestSettingPageControls:
    """Sozlama ekranidagi tugmalar turga qarab quriladi."""

    async def test_a_bool_page_offers_yes_and_no(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:key:cache.enabled", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert "adm:set:cache.enabled:true" in callbacks
        assert "adm:set:cache.enabled:false" in callbacks

    async def test_a_choice_page_offers_every_choice(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Tanlovli sozlamada matn kiritish shart emas — hammasi tugmada."""
        key = "ui.default_language"
        spec = get_spec(key)
        assert spec.choices, "sinov uchun tanlovli sozlama kerak"

        await dispatcher.feed_update(bot, make_callback(f"adm:key:{key}", tg_id=BOOTSTRAP_ADMIN_ID))

        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        for choice in spec.choices:
            assert f"adm:set:{key}:{choice}" in callbacks, f"{choice} tugmasi yo'q"

    async def test_a_bounded_int_page_offers_a_stepper(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(
            bot, make_callback("adm:key:gate.slots", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        callbacks = _callbacks(telegram_state, BOOTSTRAP_ADMIN_ID)
        assert "adm:step:gate.slots:1" in callbacks
        assert "adm:step:gate.slots:-1" in callbacks
