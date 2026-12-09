"""Xato ekrani: sabab va keyingi qadam.

Ilgari `extract_failed` hamma narsani yutardi — geo-blok, yosh cheklovi va
tarmoq uzilishi bir xil "havolani tekshiring" matnini berardi. Va xato
boshi berk ko'cha edi: tugma yo'q, foydalanuvchi havolani qaytadan
yuborishi kerak edi.
"""

from __future__ import annotations

import json

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.modules.download.infrastructure.extractor import _classify
from app.shared.core.errors import (
    AuthRequiredError,
    ExtractorError,
    GeoBlockedError,
    MediaNotFoundError,
    MediaTooLargeError,
    NetworkUnreachableError,
    NoDiskSpaceError,
    PlatformRateLimitError,
    TezSaverError,
    UnsupportedUrlError,
)
from app.shared.i18n.catalog import CATALOG
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = pytest.mark.integration


class TestClassifyingYtDlpFailures:
    """yt-dlp bitta matn qaytaradi — sababni o'shandan ajratamiz."""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            (
                "ERROR: The uploader has not made this video available in your country",
                GeoBlockedError,
            ),
            ("Video unavailable. This video is geo-restricted", GeoBlockedError),
            ("Sign in to confirm you're not a bot", AuthRequiredError),
            ("Please confirm your age to continue", AuthRequiredError),
            ("This video is age-restricted", AuthRequiredError),
            ("HTTP Error 429: Too Many Requests", PlatformRateLimitError),
            ("Rate limit exceeded, try later", PlatformRateLimitError),
            ("Video unavailable, it has been removed", MediaNotFoundError),
            # YouTube aynan shunday yozadi. "not available" bunga mos kelmaydi
            # va bu xato umumiy `ExtractorError` ga tushib ketardi.
            ("ERROR: [youtube] BaW_jenozKc: This video is unavailable", MediaNotFoundError),
            ("This post is private", MediaNotFoundError),
            ("HTTP Error 404: Not Found", MediaNotFoundError),
            # yt-dlp chegaradan katta faylni shunday rad etadi. Naqsh
            # bo'lmaganda xabar "havolani tekshiring" bo'lardi va yonida
            # hech qachon ishlamaydigan "qayta urinish" tugmasi chiqardi.
            (
                "File is larger than max-filesize (51234567 bytes > 5242880 bytes)",
                MediaTooLargeError,
            ),
        ],
    )
    def test_recognises_the_cause(self, message: str, expected: type) -> None:
        assert type(_classify(message, "https://x")) is expected

    def test_unknown_cause_stays_generic_and_retriable(self) -> None:
        """Tanilmagan sabab umumiy qoladi, lekin qayta urinish taklif qilinadi."""
        error = _classify("Cannot parse data", "https://x")
        assert type(error) is ExtractorError
        assert error.retriable is True

    def test_network_failure_gets_its_own_message(self) -> None:
        """Tarmoq uzilishida "havolani tekshiring" deyish noto'g'ri.

        2026-09-09 gacha bu ham umumiy `ExtractorError` edi va odam
        havolasini tekshirishga yuborilardi — havola esa joyida edi.
        """
        error = _classify("Connection reset by peer", "https://x")
        assert type(error) is NetworkUnreachableError
        assert error.retriable is True


class TestWhichErrorsOfferRetry:
    """Qayta urinish faqat natijani o'zgartirishi mumkin bo'lgan joyda."""

    @pytest.mark.parametrize(
        "error",
        [ExtractorError, PlatformRateLimitError, NoDiskSpaceError, NetworkUnreachableError],
    )
    def test_transient_failures_are_retriable(self, error: type[TezSaverError]) -> None:
        assert error.retriable is True

    @pytest.mark.parametrize(
        "error",
        [
            MediaNotFoundError,
            GeoBlockedError,
            AuthRequiredError,
            MediaTooLargeError,
            UnsupportedUrlError,
        ],
    )
    def test_permanent_failures_are_not(self, error: type[TezSaverError]) -> None:
        """Yopiq post qayta urinishda ham yopiq qoladi."""
        assert error.retriable is False


class TestRetryReachesTheUser:
    @staticmethod
    def _buttons(state: TelegramState, chat_id: int) -> dict[str, str]:
        for message in reversed(state.messages_to(chat_id)):
            markup = message.payload.get("reply_markup")
            if not markup:
                continue
            data = json.loads(markup) if isinstance(markup, str) else markup
            found = {
                b.get("text", ""): b.get("callback_data", "")
                for row in data.get("inline_keyboard", [])
                for b in row
            }
            if found:
                return found
        return {}

    async def test_unsupported_link_gets_no_button(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Tanilmagan havola qayta urinishda ham tanilmaydi."""
        await dispatcher.feed_update(
            bot, make_message("https://example.com/video/1", tg_id=9_500_001)
        )

        buttons = self._buttons(telegram_state, 9_500_001)
        assert not [cb for cb in buttons.values() if cb.startswith("retry:")]

    async def test_daily_limit_keeps_its_own_buttons(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Kunlik limitda PRO va Stars taklifi bor — qayta urinish emas."""
        await container.settings.set("limits.free_daily_downloads", 0)
        await dispatcher.feed_update(
            bot,
            make_message("https://www.youtube.com/watch?v=dQw4w9WgXcQ", tg_id=9_500_002),
        )

        buttons = self._buttons(telegram_state, 9_500_002)
        assert buttons, "limit ekranida umuman tugma yo'q"
        assert not [cb for cb in buttons.values() if cb.startswith("retry:")]


class TestNoTemplateLeaksIntoTheMessage:
    """Shablon o'rniga qo'yilmasa foydalanuvchi `{platforms}` so'zini ko'radi.

    Jonli sinovda aynan shu topildi: tanilmagan havolaga javob
    "Qo'llab-quvvatlanadi: {platforms}" bo'lib chiqdi.
    """

    async def test_unsupported_link_lists_real_platforms(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube", "instagram"])

        await dispatcher.feed_update(
            bot, make_message("https://example.com/video/1", tg_id=9_600_001)
        )

        page = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(9_600_001)
        )
        assert "{platforms}" not in page, f"shablon o'rniga qo'yilmadi: {page}"
        assert "YouTube" in page

    @pytest.mark.parametrize("language", list(CATALOG))
    def test_every_error_template_is_fillable(self, language: str) -> None:
        """Har bir xato matnining o'rin egallovchilari ma'lum bo'lishi kerak."""
        import string

        known = {
            "platforms",
            "platform",
            "limit",
            "size",
            "seconds",
            "detail",
            "maximum",
            "bot_username",
        }
        for key, template in CATALOG[language].items():
            if not key.startswith("error."):
                continue
            fields = {name for _, name, _, _ in string.Formatter().parse(template) if name}
            assert fields <= known, f"{language}/{key}: noma'lum o'rin egallovchi {fields - known}"
