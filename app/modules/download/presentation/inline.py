"""Inline rejim — istalgan chatda `@bot <havola>`.

Bot profilida inline allaqachon yoqilgan edi, lekin hech qanday handler yo'q
edi: foydalanuvchi javobsiz aylanani ko'rardi. E'lon qilingan va ishlamaydigan
imkoniyat butunlay yo'q imkoniyatdan yomonroq.

Bu yerda **faqat keshdagi** fayllar beriladi. Telegram inline javobga 15
soniya vaqt beradi va yuklash unga sig'maydi; keshdagi fayl esa `file_id`
bilan darhol ketadi. Kesh bo'sh bo'lsa foydalanuvchi botga yo'naltiriladi.
"""

from __future__ import annotations

import structlog
from aiogram import Router
from aiogram.types import (
    InlineQuery,
    InlineQueryResultCachedAudio,
    InlineQueryResultCachedPhoto,
    InlineQueryResultCachedVideo,
    InlineQueryResultsButton,
)

from app.infrastructure.container import Container
from app.modules.download.infrastructure import url_parser
from app.shared.core.errors import TezSaverError
from app.shared.i18n.translator import BoundTranslator

logger = structlog.get_logger(__name__)

__all__ = ["build_router", "handle_inline"]


async def handle_inline(query: InlineQuery, container: Container, t: BoundTranslator) -> None:
    """Havolani keshdan qidiradi va topilsa darhol beradi."""
    raw = (query.query or "").strip()
    cache_time = await container.settings.get_int("cache.inline_seconds")

    async def send_to_bot(text_key: str) -> None:
        """Natija o'rniga botga o'tkazuvchi tugma ko'rsatadi."""
        await query.answer(
            results=[],
            cache_time=0,
            is_personal=True,
            button=InlineQueryResultsButton(text=t(text_key), start_parameter="inline"),
        )

    if not raw:
        await send_to_bot("inline.hint")
        return

    urls = url_parser.find_urls(raw)
    if not urls:
        await send_to_bot("inline.no_link")
        return

    try:
        parsed = url_parser.parse(urls[0])
    except TezSaverError:
        await send_to_bot("inline.no_link")
        return

    cached = await container.cache.lookup_any(parsed.platform, parsed.media_id)
    if cached is None:
        # Yuklash 15 soniyaga sig'maydi — foydalanuvchini botga yuboramiz,
        # u yerda yuklab olgach fayl keshga tushadi va inline ishlay boshlaydi.
        await send_to_bot("inline.not_cached")
        return

    title = cached.title or parsed.media_id
    caption = t("download.caption", bot_username=container.bootstrap.BOT_USERNAME)
    result = _result(cached.media_type, cached.file_id, title=title, caption=caption)
    if result is None:  # pragma: no cover — kesh faqat shu uch turni saqlaydi
        await send_to_bot("inline.not_cached")
        return

    await query.answer(results=[result], cache_time=cache_time, is_personal=False)
    logger.info("inline_result_served", platform=parsed.platform, media_id=parsed.media_id)


def _result(
    media_type: str, file_id: str, *, title: str, caption: str
) -> (
    InlineQueryResultCachedVideo
    | InlineQueryResultCachedAudio
    | InlineQueryResultCachedPhoto
    | None
):
    """Kesh turiga mos inline natijani quradi."""
    if media_type == "audio":
        return InlineQueryResultCachedAudio(id=file_id[:64], audio_file_id=file_id, caption=caption)
    if media_type == "photo":
        return InlineQueryResultCachedPhoto(id=file_id[:64], photo_file_id=file_id, caption=caption)
    if media_type == "video":
        return InlineQueryResultCachedVideo(
            id=file_id[:64], video_file_id=file_id, title=title, caption=caption
        )
    return None


def build_router() -> Router:
    """Inline handler'ini yangi routerga ulaydi."""
    router = Router(name="inline")
    router.inline_query.register(handle_inline)
    return router
