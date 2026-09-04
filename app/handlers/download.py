"""Yuklash oqimi: havola, gate, sifat tanlash va yuborish."""

from __future__ import annotations

import asyncio
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.types import Audio, CallbackQuery, FSInputFile, Message, Video
from loguru import logger

from app.core.container import Container
from app.core.errors import TezSaverError
from app.handlers.common import _platform_labels
from app.i18n.translator import BoundTranslator
from app.keyboards.common import gate_keyboard, quality_keyboard
from app.models.user import User
from app.services import url_parser
from app.services.download_service import DownloadResult, Outcome
from app.services.extractor import estimate_quality_sizes
from app.services.pending_store import PendingRequest, PendingStore
from app.services.url_parser import ParsedUrl


async def handle_link(
    message: Message,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Havola yuborilganda yuklashni boshlaydi."""
    urls = url_parser.find_urls(message.text or "")
    if not urls:
        return

    quality = user.preferred_quality or None
    notice = await message.answer(t("download.detecting"))

    try:
        prepared = await container.downloads.prepare(
            tg_id=user.tg_id,
            url=urls[0],
            is_pro=is_pro,
            is_admin=is_admin,
            quality=quality,
        )
    except TezSaverError as exc:
        await notice.edit_text(_error_text(exc, t))
        return

    match prepared.outcome:
        case Outcome.MAINTENANCE:
            await notice.edit_text(t("error.maintenance"))
            return
        case Outcome.PLATFORM_DISABLED:
            platforms = await _platform_labels(container)
            await notice.edit_text(t("error.unsupported_url", platforms=platforms))
            return
        case Outcome.GATE_REQUIRED:
            assert prepared.parsed is not None
            store = PendingStore(container.redis)
            token = await store.save(
                PendingRequest(
                    tg_id=user.tg_id,
                    url=urls[0],
                    platform=prepared.parsed.platform,
                    media_id=prepared.parsed.media_id,
                    # Bo'sh sifat = gate'dan keyin picker ko'rsatiladi; preferred
                    # bo'lsa o'sha ishlatiladi. Link va gate oqimlari izchil.
                    quality=quality or "",
                )
            )
            await notice.edit_text(
                t("gate.title"),
                reply_markup=gate_keyboard(prepared.gate_channels, t, pending_token=token),
            )
            return

    assert prepared.parsed is not None

    # Sifat tanlash ziddiyati hal qilinishi:
    #   * `preferred_quality` o'rnatilgan bo'lsa — picker o'tkazib yuboriladi va
    #     to'g'ridan-to'g'ri yuklanadi ("sifat eslab qolinishi" feature'i).
    #   * o'rnatilmagan bo'lsa — hajm bilan picker ko'rsatiladi (standart tajriba).
    # Ikkalasi ziddiyatsiz: picker standart, eslab qolish esa ixtiyoriy qisqartma.
    if user.preferred_quality:
        await _run_download(
            notice=notice,
            container=container,
            user=user,
            is_pro=is_pro,
            t=t,
            parsed=prepared.parsed,
            quality=prepared.quality,
        )
        return

    await _offer_quality(notice=notice, container=container, user=user, t=t, parsed=prepared.parsed)


async def _offer_quality(
    *,
    notice: Message,
    container: Container,
    user: User,
    t: BoundTranslator,
    parsed: ParsedUrl,
) -> None:
    """Media haqida ma'lumot olib, hajm bilan sifat tanlash ko'rsatadi.

    probe — qo'shimcha tarmoq so'rovi; u faqat shu yerda, ya'ni rate/gate/daily
    tekshiruvlaridan keyin bajariladi (`prepare()` ularni allaqachon o'tkazgan).
    probe yiqilsa, picker hajmsiz ko'rsatiladi — oqim to'xtamaydi.
    """
    offered = [str(q) for q in await container.settings.get_list("downloader.offered_qualities")]
    title = parsed.media_id
    sizes: dict[str, str] = {}

    try:
        info = await container.extractor.probe(parsed.canonical_url, platform=parsed.platform)
        title = info.title or title
        sizes = estimate_quality_sizes(info, offered)
    except TezSaverError:
        pass  # probe yiqildi — hajmsiz picker
    except Exception:
        logger.exception("probe kutilmagan xatolik: {}", parsed.canonical_url)

    store = PendingStore(container.redis)
    token = await store.save(
        PendingRequest(
            tg_id=user.tg_id,
            url=parsed.original_url,
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality="",  # sifat hali tanlanmagan
        )
    )
    await notice.edit_text(
        t("download.choose_quality", title=title),
        parse_mode="HTML",
        reply_markup=quality_keyboard(offered, t, token=token, sizes=sizes),
    )


async def handle_quality_choice(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """`dl:{token}:{quality}` — foydalanuvchi sifatni tanladi."""
    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3:
        await callback.answer()
        return
    _, token, quality = parts

    offered = [str(q) for q in await container.settings.get_list("downloader.offered_qualities")]
    if quality not in offered:
        await callback.answer()
        return

    store = PendingStore(container.redis)
    pending = await store.load(token)
    if pending is None or not isinstance(callback.message, Message):
        await callback.answer(t("error.unknown"), show_alert=True)
        return
    await store.discard(token)

    parsed = ParsedUrl(
        platform=pending.platform,
        media_id=pending.media_id,
        canonical_url=url_parser.parse(pending.url).canonical_url,
        original_url=pending.url,
    )
    await callback.answer()
    await callback.message.edit_text(t("download.working"))
    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=quality,
    )


async def handle_gate_check(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """«Tasdiqlash» bosilganda obunani qayta tekshiradi va so'rovni davom ettiradi."""
    token = (callback.data or "").rsplit(":", 1)[-1]
    store = PendingStore(container.redis)
    pending = await store.load(token)

    if pending is None:
        await callback.answer(t("error.unknown"), show_alert=True)
        return

    # Kesh tufayli eski natija qaytmasligi uchun majburan yangilaymiz.
    for channel in await container.gate.active_channels():
        await container.gate.invalidate_membership(channel.chat_id, user.tg_id)

    decision = await container.gate.check(user.tg_id, is_pro=is_pro)
    if decision.requires_action:
        await callback.answer(t("gate.not_subscribed"), show_alert=True)
        return

    await container.gate.record_subscriptions(user.id, list(await container.gate.active_channels()))
    await store.discard(token)
    await callback.answer(t("gate.passed"))

    if not isinstance(callback.message, Message):
        return

    parsed = ParsedUrl(
        platform=pending.platform,
        media_id=pending.media_id,
        canonical_url=url_parser.parse(pending.url).canonical_url,
        original_url=pending.url,
    )
    if not pending.quality:
        # Preferred sifat yo'q — obunadan keyin picker ko'rsatiladi.
        await _offer_quality(
            notice=callback.message, container=container, user=user, t=t, parsed=parsed
        )
        return

    await callback.message.edit_text(t("download.working"))
    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=pending.quality,
    )


async def handle_redownload(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """Tarixdan qayta yuklash. Keshdan darhol, kesh bo'sh bo'lsa qayta yuklaydi."""
    try:
        download_id = int((callback.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.answer()
        return

    record = await container.downloads.download_by_id(download_id, user_db_id=user.id)
    if record is None:
        # Yozuv yo'q yoki boshqa foydalanuvchiniki — ikkalasida ham rad etamiz.
        await callback.answer(t("error.unknown"), show_alert=True)
        return

    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    parsed = ParsedUrl(
        platform=record.platform,
        media_id=record.media_id,
        canonical_url=url_parser.parse(record.source_url).canonical_url,
        original_url=record.source_url,
    )
    await callback.answer()
    notice = await callback.message.answer(t("download.working"))
    await _run_download(
        notice=notice,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=record.quality,
    )


async def _run_download(
    *,
    notice: Message,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
    parsed: ParsedUrl,
    quality: str,
) -> None:
    """Yuklashni bajaradi va natijani yuboradi.

    `service.use_worker` yoqilgan bo'lsa vazifa navbatga qo'yiladi va bu
    yerda kutilmaydi — natijani worker yuboradi.
    """
    queued = await container.queue.enqueue(
        "download_task",
        user_db_id=user.id,
        tg_id=user.tg_id,
        chat_id=notice.chat.id,
        notice_message_id=notice.message_id,
        platform=parsed.platform,
        media_id=parsed.media_id,
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        quality=quality,
        is_pro=is_pro,
        language=t.language,
    )
    if queued is not None:
        await notice.edit_text(t("download.queued"))
        return

    await notice.edit_text(t("download.working"))

    try:
        result = await container.downloads.execute(
            user_db_id=user.id,
            tg_id=user.tg_id,
            parsed=parsed,
            quality=quality,
            is_pro=is_pro,
        )
    except TezSaverError as exc:
        await notice.edit_text(_error_text(exc, t))
        return
    except Exception:
        logger.exception("Yuklashda kutilmagan xatolik: {}", parsed.canonical_url)
        await notice.edit_text(t("error.unknown"))
        return

    await notice.edit_text(t("download.uploading"))
    if notice.bot is None:  # pragma: no cover — aiogram har doim biriktiradi
        return
    await send_result(
        bot=notice.bot,
        chat_id=notice.chat.id,
        notice_message_id=notice.message_id,
        container=container,
        t=t,
        result=result,
        parsed=parsed,
        quality=quality,
    )


async def send_result(
    *,
    bot: Bot,
    chat_id: int,
    notice_message_id: int | None,
    container: Container,
    t: BoundTranslator,
    result: DownloadResult,
    parsed: ParsedUrl,
    quality: str,
) -> None:
    """Media faylni yuboradi va `file_id` ni keshga yozadi.

    `Message` obyektiga bog'liq emas, shuning uchun worker jarayonidan ham
    chaqiriladi.
    """
    caption = t("download.caption", bot_username=container.bootstrap.BOT_USERNAME)

    async def drop_notice() -> None:
        if notice_message_id is None:
            return
        try:
            await bot.delete_message(chat_id=chat_id, message_id=notice_message_id)
        except Exception as exc:  # pragma: no cover — xabar allaqachon o'chirilgan
            logger.debug("Kutish xabari o'chirilmadi ({}): {}", chat_id, exc)

    if result.file_id is not None:
        # Kesh hit: fayl Telegram serverida, qayta yuklanmaydi.
        if result.media_type == "audio":
            await bot.send_audio(chat_id=chat_id, audio=result.file_id, caption=caption)
        else:
            await bot.send_video(chat_id=chat_id, video=result.file_id, caption=caption)
        await drop_notice()
        return

    if result.file_path is None:  # pragma: no cover — mantiqan yetib bo'lmaydi
        await bot.send_message(chat_id=chat_id, text=t("error.unknown"))
        return

    path = Path(result.file_path)
    upload = FSInputFile(path, filename=path.name)

    media: Audio | Video | None
    if result.media_type == "audio":
        sent = await bot.send_audio(
            chat_id=chat_id, audio=upload, caption=caption, title=result.title
        )
        media = sent.audio
    else:
        sent = await bot.send_video(
            chat_id=chat_id,
            video=upload,
            caption=caption,
            duration=result.duration_s,
            supports_streaming=True,
        )
        media = sent.video

    if media is not None:
        await container.downloads.remember_file_id(
            download_id=result.download_id,
            parsed=parsed,
            quality=quality,
            file_id=media.file_id,
            file_unique_id=media.file_unique_id,
            file_size=getattr(media, "file_size", None),
            media_type=result.media_type,
            title=result.title,
            duration_s=result.duration_s,
        )

    # Diskdan o'chirish bloklovchi amal — hodisalar siklini to'xtatmaslik uchun
    # alohida oqimda bajariladi.
    await asyncio.to_thread(path.unlink, True)
    await drop_notice()


def _error_text(exc: TezSaverError, t: BoundTranslator) -> str:
    """Xatolikni foydalanuvchi tiliga aylantiradi."""
    context = dict(exc.context)
    if exc.message_key == "error.rate_limited":
        context["seconds"] = round(float(context.get("retry_after", 0)), 1)
    if exc.message_key == "error.media_too_large":
        context["size"] = round(int(context.get("size", 0)) / 1_048_576, 1)
        context["limit"] = round(int(context.get("limit", 0)) / 1_048_576)
    context.setdefault("detail", exc.detail)
    return t(exc.message_key, **context)


def build_router() -> Router:
    """`download` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="download")
    router.message.register(handle_link, F.text.regexp(r"https?://"))
    router.callback_query.register(handle_gate_check, F.data.startswith("gate:check:"))
    router.callback_query.register(handle_redownload, F.data.startswith("re:"))
    router.callback_query.register(handle_quality_choice, F.data.startswith("dl:"))
    return router
