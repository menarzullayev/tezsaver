"""Sifat tanlash oqimi (hajm bilan).

Yangi standart: havola → hajm bilan picker → tanlash → yuklash. `@Gozilla_bot`
naqshi. `preferred_quality` o'rnatilgan bo'lsa picker o'tkazib yuboriladi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 970_009
#: Ataylab mavjud bo'lmagan reel. Haqiqiy havola bo'lsa probe muvaffaqiyatli
#: ishlaydi va bu tez testlar chinakam Instagram'ga chiqib, video yuklab
#: oladi — testlar tarmoqqa bog'liq va sekin bo'lib qoladi. Soxta kod bilan
#: probe darhol yiqiladi, picker esa hajmsiz ko'rsatiladi — bu testlar
#: tekshiradigan holat aynan shu.
REEL = "https://www.instagram.com/reel/Cxxxxxxxxxx/"


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [
        str(m.payload.get("text") or m.payload.get("caption") or "")
        for m in state.messages_to(chat_id)
    ]


def _quality_buttons(state: TelegramState, chat_id: int) -> dict[str, str]:
    """Oxirgi picker xabaridan {tugma_matni: callback_data}."""
    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        buttons = {
            b.get("text", ""): b.get("callback_data", "")
            for row in data.get("inline_keyboard", [])
            for b in row
            if str(b.get("callback_data", "")).startswith("dl:")
        }
        if buttons:
            return buttons
    return {}


def _all_buttons(state: TelegramState, chat_id: int) -> dict[str, str]:
    """Oxirgi klaviaturali xabardan barcha tugmalar — filtrsiz."""
    for message in reversed(state.messages_to(chat_id)):
        markup = message.payload.get("reply_markup")
        if not markup:
            continue
        data = json.loads(markup) if isinstance(markup, str) else markup
        buttons = {
            b.get("text", ""): b.get("callback_data", "")
            for row in data.get("inline_keyboard", [])
            for b in row
        }
        if buttons:
            return buttons
    return {}


class TestPickerShown:
    async def test_link_without_preference_shows_picker(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        buttons = _quality_buttons(telegram_state, USER)
        assert buttons, "sifat tanlash tugmalari ko'rsatilmadi"
        # Video darhol yuborilmasligi kerak — avval tanlov.
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_offered_qualities_come_from_settings(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("downloader.offered_qualities", ["360p", "720p"])
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        callbacks = set(_quality_buttons(telegram_state, USER).values())
        qualities = {cb.rsplit(":", 1)[-1] for cb in callbacks}
        assert qualities == {"360p", "720p"}

    async def test_preferred_quality_skips_picker(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """ "Sifat eslab qolinishi" — o'rnatilgan bo'lsa to'g'ridan-to'g'ri yuklaydi."""
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="PREF"
        )
        await container.users.get_or_create(USER)
        await container.users.set_quality(USER, "720p")

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert not _quality_buttons(telegram_state, USER), "picker ko'rsatilmasligi kerak edi"
        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos and videos[-1].payload["video"] == "PREF"


class TestPickerChoice:
    async def test_choosing_quality_delivers_video(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="CHOSEN"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        buttons = _quality_buttons(telegram_state, USER)
        callback = next(cb for cb in buttons.values() if cb.endswith(":720p"))
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(callback, tg_id=USER))

        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos and videos[-1].payload["video"] == "CHOSEN"

    async def test_forged_quality_is_rejected(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Tugmada bo'lmagan sifatni qo'lda yuborish qabul qilinmasligi kerak.

        Ikkita sifat taklif qilinadi, aks holda picker umuman ko'rsatilmaydi
        (bitta variantda tanlov soxta bo'lardi) va soxtalashtiradigan token
        ham bo'lmaydi.
        """
        await container.settings.set("downloader.offered_qualities", ["360p", "720p"])
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        buttons = _quality_buttons(telegram_state, USER)
        token = next(iter(buttons.values())).split(":")[1]
        telegram_state.sent.clear()

        await dispatcher.feed_update(bot, make_callback(f"dl:{token}:8k", tg_id=USER))
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_expired_token_is_handled(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Muddati o'tgan yoki noma'lum token yiqilmasligi kerak."""
        await dispatcher.feed_update(bot, make_callback("dl:yoqtoken:720p", tg_id=USER))
        assert not [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_malformed_callback_does_not_crash(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_callback("dl:onlyonepart", tg_id=USER))


class TestGateThenPicker:
    async def test_picker_appears_after_gate_when_no_preference(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Tartib: gate → obuna → picker (preferred yo'q bo'lsa)."""
        from tests.support.factories import create_placement

        channel = -1007000000001
        await create_placement(container.session_factory, chat_id=channel, slot_no=1)
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))
        # Avval gate ko'rsatiladi, picker emas.
        assert not _quality_buttons(telegram_state, USER)
        assert any("obuna" in t.lower() for t in _texts(telegram_state, USER))

        # Gate tokenini olib, obuna bo'lib tasdiqlaymiz.
        gate_token = ""
        for message in reversed(telegram_state.messages_to(USER)):
            markup = message.payload.get("reply_markup")
            if not markup:
                continue
            data = json.loads(markup) if isinstance(markup, str) else markup
            for row in data.get("inline_keyboard", []):
                for b in row:
                    cb = b.get("callback_data", "")
                    if cb.startswith("gate:check:"):
                        gate_token = cb.rsplit(":", 1)[-1]
        assert gate_token

        telegram_state.set_member(channel, USER)
        telegram_state.sent.clear()
        await dispatcher.feed_update(bot, make_callback(f"gate:check:{gate_token}", tg_id=USER))

        # Endi picker ko'rsatilishi kerak.
        assert _quality_buttons(telegram_state, USER), "gate'dan keyin picker chiqmadi"


class TestPickerSkippedWhenThereIsNoChoice:
    """Tanlov soxta bo'lsa picker ko'rsatilmaydi.

    Bugun ikki marta ko'rildi: 240p video uchun to'rtta bir xil "0.5 MB"
    tugma, Facebook uchun esa balandliksiz bitta format — beshta tugma,
    hammasi ayni faylni beradi.
    """

    async def test_single_offered_quality_downloads_directly(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("downloader.offered_qualities", ["720p"])
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert not _quality_buttons(telegram_state, USER), "picker ko'rsatildi"
        assert [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]

    async def test_two_qualities_still_show_the_picker(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Haqiqiy tanlov bo'lsa picker qoladi."""
        await container.settings.set("downloader.offered_qualities", ["360p", "720p"])
        await container.cache.store(
            platform="instagram", media_id="Cxxxxxxxxxx", quality="720p", file_id="X"
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER))

        assert len(_quality_buttons(telegram_state, USER)) == 2


class TestPaidQualities:
    """Bepul shiftdan yuqori sifat Stars bilan belgilanadi.

    Tugma boshqa handler'ga ketishi shart: bosilganda yuklash emas, sotuv
    taklifi ochilishi kerak.
    """

    async def test_marks_high_quality_with_a_price(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("downloader.offered_qualities", ["720p", "1080p"])
        await container.settings.set("payments.paid_media_stars", 15)
        await container.settings.set("payments.free_quality_ceiling", "720p")

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER + 1))

        buttons = _all_buttons(telegram_state, USER + 1)
        assert buttons, "picker ko'rsatilmadi"
        paid = {text: cb for text, cb in buttons.items() if cb.startswith("pay:")}
        free = {text: cb for text, cb in buttons.items() if cb.startswith("dl:")}
        assert paid, f"pullik sifat belgilanmadi: {buttons}"
        assert free, "hamma sifat pullik bo'lib qoldi"
        assert all("Stars" in text for text in paid), paid

    async def test_zero_price_keeps_everything_free(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("payments.paid_media_stars", 0)

        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER + 2))

        buttons = _all_buttons(telegram_state, USER + 2)
        assert buttons, "picker ko'rsatilmadi"
        assert not [cb for cb in buttons.values() if cb.startswith("pay:")]

    async def test_paying_sends_the_file_behind_a_paywall(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """`pay:` bosilganda oddiy sendVideo emas, sendPaidMedia ketishi kerak."""
        await container.settings.set("downloader.offered_qualities", ["720p", "1080p"])
        await container.settings.set("payments.paid_media_stars", 15)
        # Pullik keshga yoziladi: bepul nusxa bu yo'lga ataylab ko'rinmaydi.
        await container.cache.store(
            platform="instagram",
            media_id="Cxxxxxxxxxx",
            quality="1080p",
            file_id="X",
            is_paid=True,
        )
        await dispatcher.feed_update(bot, make_message(REEL, tg_id=USER + 3))

        buttons = _all_buttons(telegram_state, USER + 3)
        callback = next(cb for cb in buttons.values() if cb.startswith("pay:"))
        await dispatcher.feed_update(bot, make_callback(callback, tg_id=USER + 3))

        sent = [m for m in telegram_state.messages_to(USER + 3) if m.method == "sendPaidMedia"]
        assert sent, "pullik yuborish bo'lmadi"
        assert not [m for m in telegram_state.messages_to(USER + 3) if m.method == "sendVideo"], (
            "fayl bepul ham yuborilib ketdi"
        )
        assert int(sent[0].payload["star_count"]) == 15
        assert str(sent[0].payload.get("payload", "")).endswith(":15"), "narx payloadda yo'q"
