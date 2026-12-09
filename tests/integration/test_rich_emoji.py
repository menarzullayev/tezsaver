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
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.modules.settings.infrastructure.service import SettingsService
from app.shared.i18n.custom_emoji import decorate, icon_id, split_icon
from app.shared.middlewares.rich_emoji import RichEmojiMiddleware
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

    def test_an_existing_tag_is_left_alone(self) -> None:
        """Tayyor teg ikkinchi marta o'ralmasligi kerak.

        Platforma logolari matnga to'g'ridan-to'g'ri teg bo'lib qo'yiladi:
        seed `alt -> ID` bo'yicha kalitlanadi va to'rtta har xil logo bir
        xil alt'ga ega bo'lsa, u ularni ajrata olmaydi. Ilgari `decorate`
        bunday bo'lakni yana o'rardi va ichma-ich teg chiqardi — Telegram
        buni qabul qilmaydi, ya'ni butun xabar ketmasdi.
        """
        tagged = '<tg-emoji emoji-id="12345">▶️</tg-emoji>'
        out = decorate(f"{tagged} <b>YouTube</b>")

        assert out.startswith(tagged), out
        assert out.count("<tg-emoji") == 1, out

    def test_a_quote_is_left_as_the_author_wrote_it(self) -> None:
        """Iqtibos — begona matn: Instagram posti, YouTube tavsifi.

        `_SUBSTITUTES` bizning interfeys uchun tanlangan: muallifning `💡` si
        `🪄` bo'lib qolardi, `→` esa bitta belgidan ikkitaga o'sib, 1024
        belgigacha to'ldirilgan caption'ni Telegram chegarasidan oshirardi.
        """
        quote = "<blockquote expandable>💡 → ⭐</blockquote>"
        out = decorate(f"{quote}\n⭐")

        assert out.startswith(quote), out
        assert out.count("<tg-emoji") == 1, out

    def test_a_loose_emoji_beside_a_tag_is_still_decorated(self) -> None:
        """Teg bo'lgani boshqa emojilarni bezashni to'xtatmasligi kerak."""
        out = decorate('<tg-emoji emoji-id="1">▶️</tg-emoji> ⭐')

        assert out.count("<tg-emoji") == 2, out
        assert f'emoji-id="{icon_id("⭐")}"' in out, out

    def test_an_emoji_only_label_keeps_its_text(self) -> None:
        """Faqat emojidan iborat tugma matnsiz qolmasligi kerak.

        Emojini ikonka maydoniga ko'chirsak matn bo'sh qoladi va Telegram
        butun so'rovni rad etadi: "inline keyboard button text must be
        non-empty". Admin panelidagi `✏️` va `↩️` tugmalari aynan shunday
        edi — jonli muhitda har bir sozlama ekrani ochilmasdi, testlar esa
        o'tardi, chunki soxta server buni tekshirmasdi.
        """
        for label in ("✏️", "↩️", "⭐"):
            text, cid = split_icon(label)
            assert text == label, label
            assert cid is None, label

    def test_flags_survive_as_one_unit(self) -> None:
        """Bayroq ikki kod nuqtasi — bo'lib yuborilsa ikkita harf chiqardi."""
        out = decorate("🇺🇿")
        assert out.count("<tg-emoji") == 1, out
        assert ">🇺🇿</tg-emoji>" in out


class TestPatternCoversTheCatalogue:
    """Regex diapazoni katalogdagi hamma belgini qamrashi kerak.

    Bu jimgina nuqson edi: `⏳` (yuklash indikatori, 18 marta) `\u2300`
    blokida va dastlabki namuna uni umuman ko'rmasdi — hech qanday xato
    chiqmasdi, shunchaki bezalmasdi.
    """

    def test_no_symbol_in_the_catalogue_is_skipped(self) -> None:
        import unicodedata as ud

        from app.shared.i18n.catalog import CATALOG
        from app.shared.i18n.custom_emoji import _PATTERN

        missed = set()
        for entries in CATALOG.values():
            for value in entries.values():
                if not isinstance(value, str):
                    continue
                for ch in value:
                    if ord(ch) <= 0x2000 or ud.category(ch) not in ("So", "Sk", "Sm"):
                        continue
                    if 0x1F1E6 <= ord(ch) <= 0x1F1FF:  # bayroq juftlikda qidiriladi
                        continue
                    if not _PATTERN.match(ch):
                        missed.add(ch)
        assert not missed, f"regex ushlamayotgan belgilar: {missed}"

    @pytest.mark.parametrize("emoji", ["⏳", "▶", "⭐", "⬇", "🎁", "🇺🇿", "⏸", "📚", "👀"])
    def test_known_symbols_resolve(self, emoji: str) -> None:
        assert icon_id(emoji) is not None, emoji


class TestPlatformCoverage:
    """Platformadagi (catalog + app) barcha emojilar custom_emoji_id oladi."""

    def test_catalog_emojis_are_shown_as_written(self) -> None:
        """Katalogda yozilgan emoji ekranda ham AYNAN shu bo'lishi kerak.

        `_SUBSTITUTES` premium ekvivalenti yo'q emojini yaqiniga
        almashtiradi — xabar chiroyli chiqadi, lekin ma'no o'zgarishi
        mumkin. 2026-09-10 da shu chalg'itdi: caption'ga `\U0001f91d`
        (hamkorlik) yozilgan edi, foydalanuvchi `\U0001f44d` (ma'qullash)
        ko'rdi. Endi katalogda darhol ko'rinadigan variant yoziladi, ya'ni
        kodni o'qigan odam natijani taxmin qilmaydi.
        """
        from app.shared.i18n.catalog import CATALOG
        from app.shared.i18n.custom_emoji import _PATTERN, _resolve

        swapped: dict[str, str] = {}
        for entries in CATALOG.values():
            for value in entries.values():
                for match in _PATTERN.finditer(value):
                    emoji = match.group(0)
                    shown = _resolve(emoji)[1]
                    if shown != emoji:
                        swapped[emoji] = shown

        assert not swapped, (
            "katalogdagi emoji ekranda boshqacha ko'rinadi — "
            f"o'rniga ko'rinadiganini yozing: {swapped}"
        )

    def test_all_catalog_emojis_resolve(self) -> None:
        from app.shared.i18n.catalog import CATALOG
        from app.shared.i18n.custom_emoji import _PATTERN

        missing: list[str] = []
        seen: set[str] = set()
        for entries in CATALOG.values():
            for value in entries.values():
                if not isinstance(value, str):
                    continue
                for match in _PATTERN.finditer(value):
                    emoji = match.group(0)
                    if emoji in seen:
                        continue
                    seen.add(emoji)
                    if icon_id(emoji) is None:
                        missing.append(emoji)
        assert not missing, f"custom_emoji_id yo'q: {missing}"

    def test_all_app_code_emojis_resolve(self) -> None:
        from pathlib import Path

        from app.shared.i18n.custom_emoji import _PATTERN

        missing: list[str] = []
        seen: set[str] = set()
        for path in Path("app").rglob("*.py"):
            for match in _PATTERN.finditer(path.read_text(encoding="utf-8")):
                emoji = match.group(0)
                if emoji in seen:
                    continue
                seen.add(emoji)
                if icon_id(emoji) is None:
                    missing.append(f"{emoji} ({path})")
        assert not missing, f"custom_emoji_id yo'q: {missing}"

    def test_reaction_choices_resolve(self) -> None:
        from app.modules.settings.domain.registry import REACTION_CHOICES

        for emoji in REACTION_CHOICES:
            if not emoji:
                continue
            assert icon_id(emoji) is not None, emoji


class TestSubstitutionMustStayValid:
    """Telegram `<tg-emoji>` ichida **haqiqiy emoji** talab qiladi.

    Jonli sinovda `✓` (U+2713) va `→` (U+2192) `ENTITY_TEXT_INVALID` berdi:
    ular Unicode'da matn belgisi, emoji emas. Ular ichkarida qolsa butun
    xabar ketmaydi — `/pro` umuman kelmagan edi.
    """

    @pytest.mark.parametrize(
        ("src", "shown"),
        [
            ("✓", "✔️"),
            ("→", "➡️"),
            ("⏸", "⏲️"),
            ("📚", "📖"),
            ("👀", "👁"),
        ],
    )
    def test_non_emoji_symbol_is_replaced_in_the_text(self, src: str, shown: str) -> None:
        out = decorate(src)
        assert f">{shown}</tg-emoji>" in out, out
        assert f">{src}</tg-emoji>" not in out, "emoji bo'lmagan belgi ichkarida qoldi"

    def test_every_substitute_is_itself_in_the_pack(self) -> None:
        """Almashtirish nishoni packda bo'lmasa, hech qanday foyda yo'q."""
        from app.shared.i18n.custom_emoji import _SUBSTITUTES

        for src, swap in _SUBSTITUTES.items():
            assert icon_id(swap) is not None, f"{src} → {swap}: nishon packda yo'q"


class TestMiddleware:
    async def test_html_text_is_decorated(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        await bot.send_message(chat_id=CHAT, text="❌ xato", parse_mode="HTML")
        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" in str(sent.payload["text"])

    async def test_button_gets_an_icon_field_not_a_tag(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """Tugmada entity yo'q — Telegram alohida `icon_custom_emoji_id` beradi.

        Teg u yerga tushsa foydalanuvchi `<tg-emoji…>` so'zining o'zini
        o'qigan bo'lardi.
        """
        markup = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="⭐ Obuna", callback_data="x")]]
        )
        await bot.send_message(chat_id=CHAT, text="⭐ matn", parse_mode="HTML", reply_markup=markup)

        sent = telegram_state.messages_to(CHAT)[-1]
        assert "<tg-emoji" in str(sent.payload["text"]), "matn bezalmadi"
        raw = str(sent.payload["reply_markup"])
        assert "tg-emoji" not in raw, f"tugmaga teg tushdi: {raw}"

        button = json.loads(raw)["inline_keyboard"][0][0]
        assert button["icon_custom_emoji_id"] == icon_id("⭐")
        assert button["text"] == "Obuna", "emoji matndan olib tashlanmadi"

    async def test_button_without_a_known_emoji_is_left_alone(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        markup = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🫠 nomalum", callback_data="x")]]
        )
        await bot.send_message(chat_id=CHAT, text="salom", reply_markup=markup)

        raw = str(telegram_state.messages_to(CHAT)[-1].payload["reply_markup"])
        button = json.loads(raw)["inline_keyboard"][0][0]
        assert button["text"] == "🫠 nomalum"
        assert not button.get("icon_custom_emoji_id")

    async def test_emoji_inside_the_label_stays_text(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """Ikonka bitta o'ringa ega — o'rtadagi emoji ko'chirilmasligi kerak."""
        markup = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Narx 150 ⭐", callback_data="x")]]
        )
        await bot.send_message(chat_id=CHAT, text="salom", reply_markup=markup)

        raw = str(telegram_state.messages_to(CHAT)[-1].payload["reply_markup"])
        button = json.loads(raw)["inline_keyboard"][0][0]
        assert button["text"] == "Narx 150 ⭐"
        assert not button.get("icon_custom_emoji_id")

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

    async def test_rejected_entity_falls_back_to_plain_text(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """Bezak tufayli butun xabarni yo'qotish bezakdan voz kechishdan yomon.

        Katalogga yangi belgi qo'shilsa u shartni buzishi mumkin; bunday
        holatda xabar bezaksiz baribir yetib borishi kerak.
        """
        telegram_state.fail("sendMessage", 400, "Bad Request: ENTITY_TEXT_INVALID")
        telegram_state.call_counts.clear()

        with pytest.raises(TelegramBadRequest):
            await bot.send_message(chat_id=CHAT, text="❌ xato", parse_mode="HTML")

        assert telegram_state.call_counts.get("sendMessage") == 2, "bezaksiz qayta urinish bo'lmadi"

    async def test_other_errors_are_not_retried(
        self, bot: Bot, rich: None, telegram_state: TelegramState
    ) -> None:
        """Faqat entity xatosi qayta uriladi — qolgani ikki marta ketmasin."""
        telegram_state.fail("sendMessage", 400, "Bad Request: chat not found")
        telegram_state.call_counts.clear()

        with pytest.raises(TelegramBadRequest):
            await bot.send_message(chat_id=CHAT, text="❌ xato", parse_mode="HTML")

        assert telegram_state.call_counts.get("sendMessage") == 1
