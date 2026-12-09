"""O'chirilgan platformaga aniq javob.

2026-09-04: TikTok O'zbekistonda tarmoq darajasida bloklangan, shuning uchun
u reyestrda o'chirib qo'yildi. O'sha paytda bot "Bu havolani tanimadim"
deb javob berardi — bu noto'g'ri, chunki havola tanilgan edi.
"""

from __future__ import annotations

from typing import cast

import pytest
from aiogram import Bot, Dispatcher

from app.infrastructure.container import Container
from app.shared.i18n.catalog import CATALOG
from app.shared.i18n.translator import BoundTranslator
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_message

pytestmark = [pytest.mark.e2e, pytest.mark.requires_redis]

USER = 970_050
TIKTOK = "https://vt.tiktok.com/ZSXWQSdUQ/"


def _texts(state: TelegramState, chat_id: int) -> list[str]:
    return [str(m.payload.get("text") or "") for m in state.messages_to(chat_id)]


class TestDisabledPlatform:
    async def test_names_the_platform(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube", "instagram"])
        await dispatcher.feed_update(bot, make_message(TIKTOK, tg_id=USER))

        texts = " ".join(_texts(telegram_state, USER))
        # Brend nomi `PLATFORM_LABELS` dan olinadi: `.capitalize()`
        # "TikTok" ni "Tiktok" ga, "X (Twitter)" ni "X (twitter)" ga
        # aylantirardi — nom noto'g'ri yozilsa bot havaskor ko'rinadi.
        assert "TikTok" in texts, "qaysi platforma o'chirilgani aytilmadi"
        assert "tanimadim" not in texts, "havola tanilgan, 'tanimadim' noto'g'ri"

    async def test_lists_what_still_works(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube", "instagram"])
        await dispatcher.feed_update(bot, make_message(TIKTOK, tg_id=USER))

        texts = " ".join(_texts(telegram_state, USER)).lower()
        assert "youtube" in texts
        assert "instagram" in texts

    async def test_no_download_is_attempted(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Javob tarmoqqa chiqmasdan, darhol berilishi kerak."""
        await container.settings.set("platforms.enabled", ["youtube"])
        await dispatcher.feed_update(bot, make_message(TIKTOK, tg_id=USER))

        assert not [m for m in telegram_state.sent if m.method == "sendVideo"]

    async def test_enabled_platform_is_unaffected(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Yoqilgan platforma bu xabarni ko'rmasligi kerak."""
        await container.settings.set("platforms.enabled", ["youtube", "instagram"])
        await container.users.get_or_create(USER)
        await dispatcher.feed_update(bot, make_message("https://youtu.be/dQw4w9WgXcQ", tg_id=USER))

        texts = " ".join(_texts(telegram_state, USER))
        assert "o'chirib qo'yilgan" not in texts

    async def test_unknown_link_still_says_unrecognised(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        telegram_state: TelegramState,
    ) -> None:
        """Haqiqatan tanilmagan havola uchun eski xabar qolishi kerak."""
        await dispatcher.feed_update(bot, make_message("https://example.com/video/1", tg_id=USER))
        texts = " ".join(_texts(telegram_state, USER))
        assert "tanimadim" in texts


class TestBlockedPlatformExplainsItself:
    """O'chirilgan platformaning sababi aytilishi kerak.

    TikTok O'zbekistonda tarmoq darajasida bloklangan — bu bizning
    qarorimiz emas. Sababsiz xabar foydalanuvchiga botning kamchiligi bo'lib
    ko'rinadi va ishonchni yo'qotadi.
    """

    async def test_tiktok_says_why(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        await container.settings.set("platforms.enabled", ["youtube", "instagram"])

        await dispatcher.feed_update(
            bot, make_message("https://www.tiktok.com/@user/video/123456789", tg_id=7_700_001)
        )

        page = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(7_700_001)
        )
        assert "TikTok" in page
        assert CATALOG["uz"]["platform_note.tiktok"] in page, f"sabab aytilmadi: {page[:200]}"

    async def test_a_platform_without_a_note_stays_plain(
        self,
        dispatcher: Dispatcher,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Izohi yo'q platforma uchun ortiqcha matn qo'shilmasin."""
        await container.settings.set("platforms.enabled", ["youtube"])

        await dispatcher.feed_update(bot, make_message("https://vk.com/video-1_2", tg_id=7_700_002))

        page = " ".join(
            str(m.payload.get("text") or "") for m in telegram_state.messages_to(7_700_002)
        )
        # Emoji katalogdan olinadi, qattiq yozilmaydi: premium pack qaysi
        # belgini beradi degan savol bu testning mavzusi emas.
        assert CATALOG["uz"]["error.platform_disabled"][0] in page
        assert "platform_note" not in page, "kalit matn bo'lib chiqib ketdi"


class TestNoteReachesAFailedDownload:
    """Izoh faqat platforma O'CHIRILGANDA emas, YIQILGANDA ham kerak.

    `platform_note.tiktok` to'rt tilda yozilgan, lekin kodda bitta joyda
    ishlatilardi: admin platformani o'chirib qo'yganda. TikTok yoqilgan va
    tarmoq tufayli yiqilgan holatda (O'zbekistonda odatiy holat)
    foydalanuvchi sababni bilmay "havolani tekshiring" degan javob olardi.
    """

    def test_the_note_is_appended_to_an_error(self) -> None:
        from app.modules.download.presentation.handlers import _with_platform_note

        def t(key: str, **kw: object) -> str:
            return CATALOG["uz"].get(key, key)

        out = _with_platform_note(
            "xato", "https://www.tiktok.com/@u/video/1", cast("BoundTranslator", t)
        )

        assert out.startswith("xato")
        assert CATALOG["uz"]["platform_note.tiktok"] in out

    def test_a_platform_without_a_note_is_untouched(self) -> None:
        from app.modules.download.presentation.handlers import _with_platform_note

        def t(key: str, **kw: object) -> str:
            return CATALOG["uz"].get(key, key)

        assert (
            _with_platform_note("xato", "https://youtu.be/abc", cast("BoundTranslator", t))
            == "xato"
        )
