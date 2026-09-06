"""Premium emoji bezagi.

Eng katta xavf — tugma matni: u yerda Telegram entity'ni qo'llamaydi, ya'ni
teg tushsa foydalanuvchi `<tg-emoji…>` so'zining o'zini o'qiydi. Shuning
uchun middleware faqat `text`/`caption` ni ko'radi va bu testlar aynan shu
chegarani qadaydi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.i18n.custom_emoji import decorate, icon_id
from app.middlewares.rich_emoji import RichEmojiMiddleware
from app.services.settings_service import SettingsService
from tests.support.telegram_server import TelegramState

pytestmark = pytest.mark.integration

CHAT = 980_001


@pytest.fixture
def rich(bot: Bot, settings_service: SettingsService) -> None:
    bot.session.middleware(RichEmojiMiddleware(settings_service))


class TestLookup:
    def test_variation_selector_is_ignored(self) -> None:
        """`⭐` va `⭐️` — har xil satr, packda ikkinchisi bor.

        Busiz eng ko'p ishlatiladigan belgilar topilmay qolardi.
        """
        assert icon_id("⭐") is not None
        assert icon_id("⭐") == icon_id("⭐️")

    def test_substitute_is_used_when_exact_is_missing(self) -> None:
        """`✓` packda yo'q, `✔️` bor."""
        assert icon_id("✓") == icon_id("✔️")

    def test_unknown_emoji_has_no_id(self) -> None:
        assert icon_id("🫠") is None

    def test_unknown_emoji_stays_plain(self) -> None:
        """Eng yomon holat — hozirgi ko'rinish, buzilgan matn emas."""
        assert decorate("🫠 salom") == "🫠 salom"

    def test_flags_survive_as_one_unit(self) -> None:
        """Bayroq ikki kod nuqtasi — bo'lib yuborilsa ikkita harf chiqardi."""
        out = decorate("🇺🇿")
        assert out.count("<tg-emoji") == 1, out
        assert ">🇺🇿</tg-emoji>" in out


class TestMiddleware:
    async def test_html_text_is_decorated(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        await bot.send_message(chat_id=CHAT, text="❌ xato", parse_mode="HTML")
        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" in str(sent.payload["text"])

    async def test_button_text_is_never_touched(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """Tugmada teg foydalanuvchiga xom matn bo'lib ko'rinardi."""
        markup = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⭐ Obuna", callback_data="x")]]
        )
        await bot.send_message(chat_id=CHAT, text="⭐ matn", parse_mode="HTML", reply_markup=markup)

        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" in str(sent.payload["text"]), "matn bezalmadi"
        raw = str(sent.payload["reply_markup"])
        assert "tg-emoji" not in raw, f"tugmaga teg tushdi: {raw}"
        assert "⭐ Obuna" in json.loads(raw.replace("'", '"'))["inline_keyboard"][0][0]["text"]

    async def test_plain_mode_is_left_alone(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """HTML bo'lmasa teg matn bo'lib chiqardi."""
        await bot.send_message(chat_id=CHAT, text="❌ xato")
        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" not in str(sent.payload["text"])

    async def test_setting_off_disables_it(
        self,
        bot: Bot,
        rich: None,
        settings_service: SettingsService,
        telegram_state: TelegramState,
    ) -> None:
        await settings_service.set("ui.rich_emoji", False)
        await bot.send_message(chat_id=CHAT, text="❌ xato", parse_mode="HTML")
        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" not in str(sent.payload["text"])

    async def test_caption_is_decorated_too(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        await bot.send_video(chat_id=CHAT, video="FILEID", caption="🎉 tayyor", parse_mode="HTML")
        sent = [m for m in telegram_state.messages_to(CHAT) if m.method == "sendVideo"][-1]
        assert "<tg-emoji" in str(sent.payload["caption"])
