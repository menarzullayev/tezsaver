"""Yuklash oqimi: havola, gate, sifat tanlash va yuborish."""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TypedDict, TypeVar

import structlog
from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    Audio,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaAudio,
    InputMediaVideo,
    InputPaidMediaLivePhoto,
    InputPaidMediaPhoto,
    InputPaidMediaVideo,
    Message,
    PaidMediaPurchased,
    PhotoSize,
    ReactionTypeEmoji,
    Video,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.utils.media_group import MediaGroupBuilder
from magic_filter import RegexpMode
from redis.exceptions import RedisError

from app.infrastructure.container import Container
from app.modules.download.infrastructure import time_range, url_parser
from app.modules.download.infrastructure.download_service import (
    DownloadBatch,
    DownloadResult,
    Outcome,
)
from app.modules.download.infrastructure.extractor import (
    available_qualities,
    estimate_quality_sizes,
)
from app.modules.download.infrastructure.pending_store import PendingRequest, PendingStore
from app.modules.download.infrastructure.time_range import TimeRange
from app.modules.download.infrastructure.url_parser import ParsedUrl
from app.modules.settings.domain.registry import PLATFORM_LABELS
from app.modules.settings.presentation.platforms import platform_labels
from app.modules.sponsors.presentation.keyboards import gate_keyboard
from app.modules.users.infrastructure.model import User
from app.shared.core.errors import (
    DailyLimitReachedError,
    ExtractorError,
    MediaTooLargeError,
    TezSaverError,
)
from app.shared.i18n.catalog import CATALOG, FALLBACK_LANGUAGE
from app.shared.i18n.custom_emoji import decorate
from app.shared.i18n.translator import BoundTranslator
from app.shared.presentation.keyboards import quality_keyboard
from app.shared.utils.media_metadata import format_caption_meta, quote_text, truncate_description

logger = structlog.get_logger(__name__)

#: Telegram tomonidan qaytarilgan natija turi (`_send_with_retry` uchun).
_T = TypeVar("_T")

#: Telegram bitta media_group'da 10 tagacha element qabul qiladi.
MAX_MEDIA_GROUP = 10


async def handle_link(
    message: Message,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Shaxsiy chatda havola yuborilganda yuklashni boshlaydi.

    Havola matnda ham, media sarlavhasida ham bo'lishi mumkin. Ikkinchisi
    amalda ko'proq uchraydi: foydalanuvchi postni boshqa chatdan **forward**
    qiladi va havola o'sha postning caption'ida keladi.

    Guruhda bu handler ishlamaydi — u yerda faqat `/dl <havola>`.

    Xabardagi HAR BIR havola ishlanadi, ketma-ket. Ilgari faqat birinchisi
    olinardi va qolgani jimgina yo'qolardi. Ketma-ket, chunki har biri
    kunlik limit va bir vaqtdagi ish chegarasidan alohida o'tadi — ya'ni
    uzun xabar botni band qilib qo'ymaydi, foydalanuvchining o'z limiti
    uni to'xtatadi.
    """
    raw = f"{message.text or ''}\n{message.caption or ''}"
    # Oraliq havoladan TASHQARIDA yoziladi, shuning uchun u butun matndan
    # bir marta ajratiladi va xabardagi barcha havolalarga qo'llanadi.
    _, span = time_range.extract(raw)
    for url in url_parser.find_urls(raw):
        await _process_link(
            message,
            url,
            container=container,
            user=user,
            is_pro=is_pro,
            is_admin=is_admin,
            t=t,
            span=span,
        )


async def handle_dl_command(
    message: Message,
    command: CommandObject,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Guruhda havolani faqat `/dl` buyrug'i orqali qabul qiladi.

    Guruhdagi oddiy havolaga javob berilmaydi: `handle_link` faqat
    `ChatType.PRIVATE` da ro'yxatga olingan. Shaxsiy chatda ham ishlaydi —
    havolani buyruq bilan yuborish mumkin.

    Gate va kunlik limit shu yo'lda ham qo'llanadi: ular
    `DownloadService.execute()` ichida, ya'ni handler'dan qat'i nazar.

    **Eslatma.** 2026-09-10 da `getMe` `can_read_all_group_messages: True`
    qaytardi — maxfiylik rejimi @BotFather'da O'CHIQ. Ya'ni bot guruhdagi
    har bir xabarni oladi, garchi faqat `/dl` ga javob bersa ham. Buni
    yoqish uchun Bot API'da metod yo'q, faqat @BotFather (ADR-022).
    """
    payload = (command.args or "").strip()
    urls = url_parser.find_urls(payload) if payload else []
    if not urls:
        handle = url_parser.instagram_handle(payload) if payload else None
        if handle is None:
            await message.answer(t("group.dl_usage"), parse_mode="HTML")
            return
        urls = [f"https://www.instagram.com/{handle}/"]
    for url in urls:
        await _process_link(
            message, url, container=container, user=user, is_pro=is_pro, is_admin=is_admin, t=t
        )


async def handle_instagram_handle(
    message: Message,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Shaxsiy chatda yalang Instagram username — HD profil rasmi.

    Guruhda yoqilmaydi: `foo_bar` odatdagi suhbatda ham uchraydi va har
    xabar Instagram so'roviga aylanardi. Guruhda `/dl texno__bazzar`.
    """
    handle = url_parser.instagram_handle((message.text or "").strip())
    if handle is None:
        return
    await _process_link(
        message,
        f"https://www.instagram.com/{handle}/",
        container=container,
        user=user,
        is_pro=is_pro,
        is_admin=is_admin,
        t=t,
    )


def _pending_span(pending: PendingRequest) -> TimeRange | None:
    """Saqlangan so'rovdan kesish oralig'ini tiklaydi.

    Gate va sifat tanlash so'rovni to'xtatib turadi: oraliq `PendingRequest`
    da saqlanmasa, foydalanuvchi tugma bosgach kesish jimgina yo'qolardi.
    """
    if pending.trim_start is None or pending.trim_end is None:
        return None
    return TimeRange(start_s=pending.trim_start, end_s=pending.trim_end)


async def _process_link(
    message: Message,
    url: str,
    *,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
    t: BoundTranslator,
    span: TimeRange | None = None,
) -> None:
    """Bitta havola uchun yuklash oqimini boshlaydi."""
    await _sweep_sponsor_slots(message, container)

    # Guruhda alohida hisoblagich: shaxsiy limit odamga tegishli, lekin
    # bitta faol guruh o'nlab odam bilan butun quvvatni egallab olishi
    # mumkin. Gate va shaxsiy limit bundan keyin ham to'liq ishlaydi —
    # ular `DownloadService.execute()` ichida.
    if message.chat.type != ChatType.PRIVATE:
        try:
            await container.limits.consume_group_daily(message.chat.id)
        except DailyLimitReachedError:
            await message.reply(t("group.daily_limit"))
            return

    quality = user.preferred_quality or None
    # Guruhda javob so'rovga bog'lanadi: oqimda kimga tegishli ekani
    # ko'rinib tursin.
    notice = (
        await message.reply(t("download.detecting"))
        if message.chat.type != ChatType.PRIVATE
        else await message.answer(t("download.detecting"))
    )

    try:
        prepared = await container.downloads.prepare(
            tg_id=user.tg_id,
            url=url,
            is_pro=is_pro,
            is_admin=is_admin,
            quality=quality,
        )
    except DailyLimitReachedError as exc:
        await _offer_paid_after_limit(
            notice=notice, container=container, user=user, t=t, url=url, error=exc
        )
        return
    except TezSaverError as exc:
        await _fail(notice, container, user, t, exc, url=url, quality=quality or "")
        return

    match prepared.outcome:
        case Outcome.MAINTENANCE:
            await _set_notice(notice, t("error.maintenance"))
            return
        case Outcome.PLATFORM_DISABLED:
            assert prepared.parsed is not None
            platforms = await platform_labels(container)
            text = t(
                "error.platform_disabled",
                platform=PLATFORM_LABELS.get(
                    prepared.parsed.platform, prepared.parsed.platform.capitalize()
                ),
                platforms=platforms,
            )
            # Katalogdan oldin tekshiriladi: `t()` topilmagan kalitga
            # ogohlantirish yozadi va izohi yo'q platformalarda log bekorga
            # to'lardi. `_with_platform_note` da ham xuddi shu naqsh.
            note_key = f"platform_note.{prepared.parsed.platform}"
            if note_key in CATALOG[FALLBACK_LANGUAGE]:
                text = f"{text}\n\n{t(note_key)}"
            await _set_notice(notice, text)
            return
        case Outcome.GATE_REQUIRED:
            assert prepared.parsed is not None
            store = PendingStore(container.redis)
            token = await store.save(
                PendingRequest(
                    tg_id=user.tg_id,
                    url=url,
                    platform=prepared.parsed.platform,
                    media_id=prepared.parsed.media_id,
                    quality=quality or "",
                    trim_start=span.start_s if span else None,
                    trim_end=span.end_s if span else None,
                )
            )
            await container.gate.count_shown()
            await _set_notice(
                notice,
                t("gate.title"),
                reply_markup=gate_keyboard(
                    prepared.gate_channels,
                    t,
                    pending_token=token,
                    paid_stars=await container.paid_media.price(),
                ),
            )
            return

    assert prepared.parsed is not None

    if user.preferred_quality:
        delivered = await _run_download(
            notice=notice,
            container=container,
            user=user,
            is_pro=is_pro,
            t=t,
            parsed=prepared.parsed,
            quality=prepared.quality,
            span=span,
        )
        if delivered:
            await _mark_done(message, container)
        return

    await _offer_quality(
        notice=notice,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=prepared.parsed,
        span=span,
    )


@dataclass(slots=True)
class _Progress:
    """Yuklash foizi — yt-dlp oqimi yozadi, async puls o'qiydi.

    Oddiy `float` yetarli: bitta yozuvchi, bitta o'quvchi va yo'qolgan
    yangilanish faqat foiz bir marta kech ko'rinishiga olib keladi.
    """

    percent: float = 0.0

    def set(self, value: float) -> None:
        """yt-dlp oqimidan chaqiriladi."""
        self.percent = value


@asynccontextmanager
async def _working_indicator(
    notice: Message, container: Container, t: BoundTranslator, progress: _Progress
) -> AsyncIterator[None]:
    """Yuklash davomida "video yubormoqda" indikatorini yoqib turadi.

    Telegram indikatorni 5 soniyada o'chiradi, ya'ni uni takrorlash kerak —
    bu bitta chaqiruv emas, fon vazifasi. Xabar esa kamdan-kam yangilanadi:
    har `editMessageText` FloodWait xavfini oshiradi, va aynan shu turdagi
    muammo yuklash **tugagandan keyin** yiqilishga olib kelardi.
    """
    interval = await container.settings.get_int("ui.progress_interval_seconds")
    step = await container.settings.get_int("ui.progress_step_percent")
    use_draft = await container.settings.get_bool("ui.progress_draft")
    if interval <= 0 or notice.bot is None:
        yield
        return

    async def show(percent: int) -> None:
        """Foizni ko'rsatadi — draft orqali yoki xabarni tahrirlab.

        `sendMessageDraft` (Bot API 9.5) native "yozmoqda" pufagida
        animatsiya beradi: chat tarixiga tushmaydi va `editMessageText`
        chegarasiga urilmaydi. Draft yiqilsa (eski server, tarmoq) xabar
        tahririga qaytiladi — foiz ko'rsatilmay qolgandan yaxshiroq.
        """
        text = t("download.working_percent", percent=percent)
        if use_draft:
            with suppress(TelegramAPIError):
                bot = notice.bot
                assert bot is not None
                await bot.send_message_draft(
                    chat_id=notice.chat.id, draft_id=notice.message_id, text=text
                )
                return
        await _set_notice(notice, text)

    async def pulse() -> None:
        shown = 0
        while True:
            with suppress(TelegramAPIError):
                bot = notice.bot
                assert bot is not None
                await bot.send_chat_action(chat_id=notice.chat.id, action=ChatAction.UPLOAD_VIDEO)
            if step > 0:
                current = int(progress.percent)
                if current >= shown + step:
                    shown = current - current % step
                    await show(shown)
            await asyncio.sleep(interval)

    task = asyncio.create_task(pulse())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def _sweep_sponsor_slots(message: Message, container: Container) -> None:
    """Muddati tugagan homiy slotlarini yopadi va adminga xabar beradi.

    Rejalashtiruvchi ataylab qo'shilmagan: doimiy ishlaydigan ikkinchi jarayon
    yana bitta buziladigan narsa bo'lardi. Yuklash so'rovi — botdagi yagona
    muntazam hodisa, shuning uchun tekshiruv shu yerga ilinadi.

    Redis kaliti chegara sifatida ishlaydi: har yuklashda emas, sozlamada
    ko'rsatilgan oraliqda bir marta. Redis javob bermasa tekshiruv o'tkazib
    yuboriladi — bu yuklashni to'xtatish uchun sabab emas.
    """
    seconds = await container.settings.get_int("service.slot_sweep_seconds")
    if seconds <= 0:
        return
    try:
        if not await container.redis.set("sponsor:sweep", "1", nx=True, ex=seconds):
            return
    except RedisError:  # pragma: no cover — Redis yiqilgan
        return

    closed = await container.sponsors.sweep_expired()
    if not closed or message.bot is None:
        return

    dynamic = await container.settings.get_list("service.admin_ids")
    admins = {*container.bootstrap.BOOTSTRAP_ADMIN_IDS, *(int(i) for i in dynamic)}
    for placement_id in closed:
        report = await container.sponsors.report(placement_id)
        if report is None:  # pragma: no cover — hozirgina o'qilgan
            continue
        title = html.escape(report.channel_title, quote=False)
        text = (
            f"⏳ <b>{title}</b> — slot #{report.slot_no} muddati tugadi.\n"
            f"Obunachi: {report.subscribers} (jami {report.ever_subscribed}).\n"
            f"Uzaytirish taklif qilinsinmi?"
        )
        for admin_id in admins:
            try:
                await message.bot.send_message(admin_id, text, parse_mode="HTML")
            except Exception as exc:
                logger.warning("admin_slot_notice_failed", admin_id=admin_id, error=str(exc))


async def _offer_paid_after_limit(
    *,
    notice: Message,
    container: Container,
    user: User,
    t: BoundTranslator,
    url: str,
    error: DailyLimitReachedError,
) -> None:
    """Kunlik limit tugaganda Stars evaziga olish yo'lini taklif qiladi.

    Sotuv o'chiq bo'lsa oddiy xato matni qoladi — foydalanuvchi hech narsa
    yo'qotmaydi, faqat qo'shimcha yo'l ko'rsatilmaydi.
    """
    stars = await container.paid_media.price()
    text = _error_text(error, t, platforms=await platform_labels(container))
    if stars <= 0:
        await _set_notice(notice, text)
        return

    try:
        parsed = url_parser.parse(url)
    except TezSaverError:  # pragma: no cover — havola shu yergacha yetgan
        await _set_notice(notice, text)
        return

    token = await PendingStore(container.redis).save(
        PendingRequest(
            tg_id=user.tg_id,
            url=url,
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality=user.preferred_quality or "",
        )
    )
    builder = InlineKeyboardBuilder()
    builder.button(text=t("paid.gate_button", stars=stars), callback_data=f"pay:{token}:")
    builder.button(text=t("gate.pro_button"), callback_data="pro:open")
    builder.adjust(1)
    await _set_notice(notice, text, reply_markup=builder.as_markup())


async def _offer_quality(
    *,
    notice: Message,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
    parsed: ParsedUrl,
    span: TimeRange | None = None,
) -> None:
    """Media haqida ma'lumot olib, hajm bilan sifat tanlash ko'rsatadi.

    probe — qo'shimcha tarmoq so'rovi; u faqat shu yerda, ya'ni rate/gate/daily
    tekshiruvlaridan keyin bajariladi (`prepare()` ularni allaqachon o'tkazgan).
    probe yiqilsa, picker hajmsiz ko'rsatiladi — oqim to'xtamaydi.

    2026-09-09 da buni o'zgartirish ko'rib chiqildi: o'lik video uchun ham
    beshta sifat taklif qilinishi va sarlavha o'rnida media ID turishi
    yomon ko'rinadi. Voz kechildi. Sabab: bu zaxira yo'l picker'ning
    yagona OFFLINE sinov yo'li — CLAUDE.md yt-dlp tarmog'ini oddiy
    testlardan chiqaradi, ya'ni probe boshqacha yiqila olmaydi
    (`tests/e2e/test_quality_picker.py` ataylab soxta havola beradi).
    To'xtatilsa 10 ta test yo'qoladi. Foydalanuvchi ko'radigan zarar esa
    xato tasnifi tuzatilgach yo'qoldi: xabar to'g'ri va foydasiz "qayta
    urinish" tugmasi chiqmaydi.
    """
    if parsed.kind == "avatar":
        # Profil rasmi: tanlaydigan sifat yo'q. probe esa yt-dlp'ning
        # ishlamaydigan `InstagramUserIE` siga urilib, hajmsiz besh sifat
        # ko'rsatardi.
        await _run_download(
            notice=notice,
            container=container,
            user=user,
            is_pro=is_pro,
            t=t,
            parsed=parsed,
            quality=await container.settings.get_str("downloader.default_quality"),
        )
        return

    offered = [str(q) for q in await container.settings.get_list("downloader.offered_qualities")]
    title = parsed.media_id
    sizes: dict[str, str] = {}
    choices = offered
    description: str | None = None

    try:
        # canonical emas, original: qisqa havolalar uchun canonical mavjud emas.
        info = await container.extractor.probe(parsed.original_url, platform=parsed.platform)
        title = info.title or title
        description = info.description
        sizes = estimate_quality_sizes(info, offered)
        choices = available_qualities(info, offered)
    except TezSaverError:
        pass  # probe yiqildi — hajmsiz picker
    except Exception:
        logger.exception("probe_unexpected_error", canonical_url=parsed.canonical_url)

    # Manba bitta variantdan ko'pini bermasa, tanlov soxta bo'ladi — to'g'ridan
    # to'g'ri yuklaymiz. Format ma'lumoti umuman yo'q bo'lsa (`choices` bo'sh)
    # ham shunday: nimani tanlash mumkinligini bilmasak, so'rashning ma'nosi yo'q.
    if len(choices) <= 1:
        await _run_download(
            notice=notice,
            container=container,
            user=user,
            is_pro=is_pro,
            t=t,
            parsed=parsed,
            quality=choices[0]
            if choices
            else await container.settings.get_str("downloader.default_quality"),
        )
        return

    store = PendingStore(container.redis)
    token = await store.save(
        PendingRequest(
            tg_id=user.tg_id,
            url=parsed.original_url,
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality="",  # sifat hali tanlanmagan
            trim_start=span.start_s if span else None,
            trim_end=span.end_s if span else None,
        )
    )
    paid_stars = await container.paid_media.price()
    paid = frozenset(
        [q for q in choices if await container.paid_media.requires_payment(q, is_pro=is_pro)]
    )
    title_esc = html.escape(title, quote=False)
    desc = truncate_description(description)
    if desc:
        picker_text = t("download.choose_quality_desc", title=title_esc, description=desc)
    else:
        picker_text = t("download.choose_quality", title=title_esc)
    await _set_notice(
        notice,
        picker_text,
        parse_mode="HTML",
        reply_markup=quality_keyboard(
            choices, t, token=token, sizes=sizes, paid=paid, stars=paid_stars
        ),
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
    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=quality,
        span=_pending_span(pending),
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
        # Ekran ham yangilanadi: qolgan kanallar ro'yxati qisqaradi.
        #
        # 2026-09-10 da jonli sinovda topildi: 10 kanaldan 3 tasiga obuna
        # bo'lgan odam «Tasdiqlash» bosgach, o'sha 10 tani QAYTA ko'rardi —
        # allaqachon obuna bo'lganlari ham joyida turardi. Qaysi biri
        # qolganini bilishning yagona yo'li hammasini birma-bir ochib
        # chiqish edi. `decision.missing` da esa aniq ro'yxat bor.
        if isinstance(callback.message, Message):
            # "message is not modified" — hech narsa o'zgarmagan bo'lsa
            # (odam yangi kanalga qo'shilmagan) Telegram tahrirni rad
            # etadi. Bu xato emas, kutilgan holat.
            with suppress(TelegramBadRequest):
                await callback.message.edit_reply_markup(
                    reply_markup=gate_keyboard(
                        decision.missing,
                        t,
                        pending_token=token,
                        paid_stars=await container.paid_media.price(),
                    )
                )
        return

    await container.gate.count_passed()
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
            notice=callback.message,
            container=container,
            user=user,
            is_pro=is_pro,
            t=t,
            parsed=parsed,
        )
        return

    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=pending.quality,
        span=_pending_span(pending),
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


async def _set_notice(
    notice: Message,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = None,
) -> None:
    """Kutish xabarini yangilaydi.

    Telegram matn va klaviatura aynan bir xil bo'lsa `edit_text` ni xato bilan
    rad etadi. Bu yerda holat o'tishlari bir necha yo'ldan kelgani uchun ayni
    matn ikki marta yozilishi mumkin — bunday takror xatolik emas, shunchaki
    o'zgarish yo'q.
    """
    try:
        await notice.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc):
            raise
        logger.debug("wait_message_unchanged", text=text)


def _with_platform_note(text: str, url: str, t: BoundTranslator) -> str:
    """Platformaga oid izohni xato matniga qo'shadi (bo'lsa)."""
    try:
        platform = url_parser.parse(url).platform
    except TezSaverError:
        return text
    # Katalogdan to'g'ridan-to'g'ri: `t()` topilmagan kalit uchun ogohlantirish
    # yozadi va izohi yo'q platformalarda log bekorga to'lardi.
    key = f"platform_note.{platform}"
    if key not in CATALOG[FALLBACK_LANGUAGE]:
        return text
    return f"{text}\n\n{t(key)}"


async def _fail(
    notice: Message,
    container: Container,
    user: User,
    t: BoundTranslator,
    exc: TezSaverError,
    *,
    url: str,
    quality: str = "",
) -> None:
    """Xatoni ko'rsatadi, foydali bo'lsa qayta urinish tugmasi bilan.

    Tugma faqat `retriable` xatolarda chiqadi. Yopiq post yoki o'chirilgan
    media qayta urinishda ham o'zgarmaydi — ishlamaydigan tugma yo'q
    tugmadan yomonroq va botni ahmoq ko'rsatadi.

    Platformada ma'lum bir cheklov bo'lsa (`platform_note.*`) u xato ostiga
    qo'shiladi. Ilgari bu matn FAQAT platforma admin tomonidan o'chirilgan
    holatda ko'rinardi: TikTok yoqilgan, lekin tarmoq tufayli yiqilgan
    holatda foydalanuvchi sababni bilmay "havolani tekshiring" degan
    javob olardi.
    """
    text = _error_text(exc, t, platforms=await platform_labels(container))
    text = _with_platform_note(text, url, t)
    # Fayl chegaradan katta bo'lsa qayta urinish befoyda, lekin pastroq
    # sifat ko'pincha sig'adi — o'sha taklif qilinadi (so'ramasdan emas:
    # foydalanuvchi boshqa sifat olishini o'zi tanlasin).
    lower = (
        await _lower_quality(container, quality) if isinstance(exc, MediaTooLargeError) else None
    )
    if not exc.retriable and lower is None:
        await _set_notice(notice, text)
        return

    try:
        parsed = url_parser.parse(url)
    except TezSaverError:  # pragma: no cover — havola shu yergacha yetgan
        await _set_notice(notice, text)
        return

    token = await PendingStore(container.redis).save(
        PendingRequest(
            tg_id=user.tg_id,
            url=url,
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality=lower or quality,
        )
    )
    builder = InlineKeyboardBuilder()
    label = t("download.lower_quality_button", quality=lower) if lower else t("error.retry_button")
    builder.button(text=label, callback_data=f"retry:{token}")
    await _set_notice(notice, text, reply_markup=builder.as_markup())


async def _lower_quality(container: Container, quality: str) -> str | None:
    """Taklif qilinadigan sifatlardan joriydan bitta past video sifat.

    Joriy sifat noma'lum bo'lsa standart sifatdan hisoblanadi. Eng pastida
    turgan bo'lsa yoki audio bo'lsa — `None`: taklif qiladigan narsa yo'q.
    """
    offered = [str(q) for q in await container.settings.get_list("downloader.offered_qualities")]
    current = quality or await container.settings.get_str("downloader.default_quality")
    if not current.endswith("p") or not current[:-1].isdigit():
        return None
    video = sorted(
        (q for q in offered if q.endswith("p") and q[:-1].isdigit()), key=lambda q: int(q[:-1])
    )
    lower = [q for q in video if int(q[:-1]) < int(current[:-1])]
    return lower[-1] if lower else None


async def _mark_done(message: Message, container: Container) -> None:
    """Foydalanuvchi havolasiga "tayyor" reaksiyasini qo'yadi.

    Bir vaqtda bir nechta havola yuborilganda qaysi biri tugaganini
    ko'rsatadi — xabar yubormasdan. Sozlama bo'sh bo'lsa o'tkazib
    yuboriladi.
    """
    emoji = (await container.settings.get_str("ui.done_reaction")).strip()
    if not emoji or message.bot is None:
        return
    try:
        await message.bot.set_message_reaction(
            chat_id=message.chat.id,
            message_id=message.message_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
        )
    except TelegramAPIError as exc:
        # Telegram ruxsat etilgan reaksiyalar ro'yxatini o'zi belgilaydi —
        # noto'g'ri emoji yuklashni bekor qilish uchun sabab emas.
        logger.warning("reaction_failed", emoji=emoji, error=str(exc))


async def _run_download(
    *,
    notice: Message,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
    parsed: ParsedUrl,
    quality: str,
    paid_stars: int = 0,
    span: TimeRange | None = None,
) -> bool:
    """Yuklashni bajaradi va natijani yuboradi.

    Returns:
        Fayl haqiqatan yetkazilgan bo'lsa `True`. Chaqiruvchi shunga qarab
        foydalanuvchi xabariga reaksiya qo'yadi.

    `paid_stars` noldan katta bo'lsa fayl `sendPaidMedia` orqali, ya'ni blur
    ostida yuboriladi va to'lovdan keyin ochiladi.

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
        await _set_notice(notice, t("download.queued"))
        return False

    await _set_notice(notice, t("download.working"))

    progress = _Progress()
    try:
        async with _working_indicator(notice, container, t, progress):
            result = await container.downloads.execute(
                user_db_id=user.id,
                tg_id=user.tg_id,
                parsed=parsed,
                quality=quality,
                is_pro=is_pro,
                paid=paid_stars > 0,
                trim=span,
                on_progress=progress.set,
            )
    except TezSaverError as exc:
        await _fail(notice, container, user, t, exc, url=parsed.original_url, quality=quality)
        return False
    except Exception:
        logger.exception("download_unexpected_error", canonical_url=parsed.canonical_url)
        await _set_notice(notice, t("error.unknown"))
        return False

    await _set_notice(notice, t("download.uploading"))
    if notice.bot is None:  # pragma: no cover — aiogram har doim biriktiradi
        return False
    try:
        await send_batch(
            bot=notice.bot,
            chat_id=notice.chat.id,
            notice_message_id=notice.message_id,
            container=container,
            t=t,
            batch=result,
            parsed=parsed,
            quality=quality,
            paid_stars=paid_stars,
        )
    except TelegramBadRequest as exc:
        if not _is_stale_file_id(exc):
            raise
        # Kesh yozuvi o'chiriladi, aks holda bu media umrbod buzuq
        # qolardi: keyingi har bir so'rov o'sha yaroqsiz `file_id` ni
        # yuborib, o'sha xatoni olardi. `cache.invalidate()` aynan shu
        # uchun yozilgan edi va 2026-09-10 gacha hech kim chaqirmasdi.
        removed = await container.cache.invalidate(parsed.platform, parsed.media_id, quality)
        logger.warning(
            "stale_cached_file_id",
            removed_count=removed,
            canonical_url=parsed.canonical_url,
        )
        await container.limits.refund_daily(user.tg_id)
        await container.downloads.mark_undelivered(
            result.download_id, error_key="error.extract_failed"
        )
        # Xato `retriable` — foydalanuvchi qayta urinish tugmasini oladi,
        # kesh esa endi bo'sh, ya'ni fayl yangidan yuklanadi.
        await _fail(
            notice,
            container,
            user,
            t,
            ExtractorError("keshdagi file_id yaroqsiz", url=parsed.original_url),
            url=parsed.original_url,
            quality=quality,
        )
        return False
    except TelegramRetryAfter as exc:
        # Urinishlar tugadi. Bu yerda tutilmasa istisno yuqoriga chiqib
        # ketardi va foydalanuvchi "yuklanmoqda" holatida qotib qolardi —
        # fayl tayyor, lekin hech qanday xabar yo'q.
        logger.warning(
            "rate_limit_not_overcome",
            retry_after=exc.retry_after,
            media_id=parsed.media_id,
        )
        await container.limits.refund_daily(user.tg_id)
        await container.downloads.mark_undelivered(result.download_id, error_key="error.bot_busy")
        await _set_notice(notice, t("error.bot_busy"))
        return False
    except Exception:
        # Yetkazish yiqilganda ham limit qaytariladi: `execute()` uni
        # allaqachon sarflagan, lekin odam hech narsa olmadi. 2026-09-10 da
        # aniqlandi — `refund_daily()` yozilgan edi, ammo uni hech kim
        # chaqirmasdi, ya'ni olinmagan fayl uchun kunlik hisobdan bittasi
        # yo'qolardi.
        await container.limits.refund_daily(user.tg_id)
        await container.downloads.mark_undelivered(result.download_id, error_key="error.unknown")
        raise
    return True


async def send_batch(
    *,
    bot: Bot,
    chat_id: int,
    notice_message_id: int | None,
    container: Container,
    t: BoundTranslator,
    batch: DownloadBatch,
    parsed: ParsedUrl,
    quality: str,
    paid_stars: int = 0,
) -> None:
    """Yuklash natijasini yuboradi va `file_id`(lar)ni keshga yozadi.

    Bitta element bo'lsa — oddiy video/audio. Karusel bo'lsa — media_group
    (Telegram bitta guruhda 10 tagacha ruxsat beradi). `Message` obyektiga
    bog'liq emas, shuning uchun worker jarayonidan ham chaqiriladi.
    """
    attempts = await container.settings.get_int("service.send_attempts")
    effect_id = "" if chat_id < 0 else await container.settings.get_str("ui.send_effect_id")
    bot_username = container.bootstrap.BOT_USERNAME
    plain = t("download.caption", bot_username=bot_username)
    # Chegara urilgan bo'lsa aytiladi — jimgina kesilmaydi. `playlistend`
    # yuklashni manbadayoq to'xtatadi (`downloader.playlist_max_items`), ya'ni
    # element soni chegaraga teng bo'lsa, ehtimol ortig'i qolgan.
    cap = await container.settings.get_int("downloader.playlist_max_items")
    capped = t("download.playlist_capped", count=cap) if len(batch.items) >= cap else ""
    # Oxirgi qatorlar caption chegarasiga matndan OLDIN kiradi: post matni
    # 1024 belgigacha to'ldiriladi, keyin qo'shilgan qator esa uni oshirib
    # butun yuborishni yiqitardi.
    tail = "\n\n".join(line for line in (await _sponsor_line(container, t), capped) if line)
    first = batch.items[0]
    meta = format_caption_meta(
        uploader=first.uploader,
        uploader_id=first.uploader_id,
        view_count=first.view_count,
        like_count=first.like_count,
        comment_count=first.comment_count,
        authors=first.authors,
    )
    if first.authors:
        # Instagram posti: yt-dlp sarlavhasi ("Video by ...") hech narsa
        # aytmaydi, post matni esa to'liq, yig'iladigan iqtibosda — karuselda ham.
        caption = _quoted_caption(
            t, first.description or "", bot_username, plain, meta=meta, tail=tail
        )
    elif batch.is_group:
        # Karuselda sarlavha ma'nosiz: elementlar bitta postning bo'laklari va
        # `show_caption_above_media` media_group'da qo'llanmaydi.
        caption = f"{plain}\n\n{tail}" if tail else plain
    else:
        caption = _titled_caption(t, first.title, bot_username, plain, meta=meta, tail=tail)

    async def drop_notice() -> None:
        if notice_message_id is None:
            return
        try:
            await bot.delete_message(chat_id=chat_id, message_id=notice_message_id)
        except Exception as exc:  # pragma: no cover — xabar allaqachon o'chirilgan
            logger.debug("wait_message_delete_failed", chat_id=chat_id, error=str(exc))

    if paid_stars > 0:
        await _send_paid(
            bot=bot,
            chat_id=chat_id,
            container=container,
            t=t,
            batch=batch,
            parsed=parsed,
            quality=quality,
            caption=caption,
            stars=paid_stars,
        )
        # Pullik mediada subtitle yuborilmaydi: u to'lov devoridan tashqarida
        # qolardi. Fayllar diskda ham qolmasin.
        await _drop_subtitles(batch)
        await drop_notice()
        return

    if batch.is_group:
        await _send_group(
            bot=bot,
            chat_id=chat_id,
            container=container,
            batch=batch,
            parsed=parsed,
            quality=quality,
            caption=caption,
            attempts=attempts,
        )
        await _send_subtitles(bot=bot, chat_id=chat_id, t=t, batch=batch, attempts=attempts)
        await drop_notice()
        return

    replaced = await _send_single(
        bot=bot,
        chat_id=chat_id,
        container=container,
        t=t,
        item=batch.items[0],
        parsed=parsed,
        quality=quality,
        caption=caption,
        attempts=attempts,
        effect_id=effect_id,
        notice_message_id=notice_message_id,
    )
    await _send_subtitles(bot=bot, chat_id=chat_id, t=t, batch=batch, attempts=attempts)
    if not replaced:
        await drop_notice()


async def _send_subtitles(
    *, bot: Bot, chat_id: int, t: BoundTranslator, batch: DownloadBatch, attempts: int
) -> None:
    """Subtitle fayllarini media ortidan alohida hujjat qilib yuboradi.

    Videoga singdirilmaydi: singdirish butun oqimni qayta kodlashni talab
    qiladi (yuklashning o'zidan uzoq) va Telegram pleyeri baribir tashqi
    trekni ko'rsatmaydi. Alohida `.srt` esa har joyda ochiladi.

    Yuborilgani ham, yiqilgani ham diskdan o'chiriladi va xatolik yuqoriga
    chiqmaydi: video allaqachon foydalanuvchida, uni subtitle uchun
    yo'qotish nomutanosib bo'lardi.
    """
    for item in batch.items:
        for path in item.subtitle_paths:
            if not path.exists():
                continue
            try:
                await _send_with_retry(
                    partial(
                        bot.send_document,
                        chat_id=chat_id,
                        document=FSInputFile(path, filename=path.name),
                        caption=t("download.subtitle_file"),
                        disable_notification=True,
                    ),
                    attempts=attempts,
                )
            except Exception as exc:
                logger.warning("subtitle_send_failed", file_name=path.name, error=str(exc))
            await asyncio.to_thread(path.unlink, True)


async def _drop_subtitles(batch: DownloadBatch) -> None:
    """Yuborilmagan subtitle fayllarini diskdan o'chiradi."""
    for item in batch.items:
        for path in item.subtitle_paths:
            await asyncio.to_thread(path.unlink, True)


async def _send_with_effect(
    factory: Callable[[str | None], Awaitable[_T]], *, effect_id: str, attempts: int
) -> _T:
    """Xabar effekti bilan yuboradi; Telegram rad etsa effektsiz qayta uradi.

    Effekt ID'lari Telegram tomonidan belgilangan qat'iy ro'yxat va vaqt
    o'tishi bilan o'zgarishi mumkin. Noto'g'ri ID `TelegramBadRequest` beradi
    — bu yuklashni yo'qotish uchun juda arzimas sabab, shuning uchun bir
    marta effektsiz qayta uriladi.

    Qayta urinish QIMMAT: `FSInputFile` ikkinchi marta boshidan yuklanadi.
    Shuning uchun chaqiruvchi bilib turib rad etiladigan holatni oldindan
    kesib tashlashi kerak — `message_effect_id` Bot API'da "for private
    chats only", ya'ni guruhda u har safar 400 beradi (`send_batch`).
    """
    if not effect_id:
        return await _send_with_retry(lambda: factory(None), attempts=attempts)
    try:
        return await _send_with_retry(lambda: factory(effect_id), attempts=attempts)
    except TelegramBadRequest as exc:
        logger.warning("message_effect_rejected", reason=exc.message)
        return await _send_with_retry(lambda: factory(None), attempts=attempts)


#: Telegram caption chegarasi. Sarlavha shundan oshsa qisqartiriladi.
_CAPTION_LIMIT = 1024

#: HTML teg — Telegram uni sanamaydi (`_visible_len`).
_TAG = re.compile(r"<[^>]+>")


async def _sponsor_line(container: Container, t: BoundTranslator) -> str:
    """Media caption'iga qo'shiladigan homiy qatori (`ads.attach_to_media`).

    Reklama matni broadcast kampaniyasidan OLINMAYDI: kampaniyalarning o'z
    yetkazish va klik hisoboti bor, ularni caption'ga tortish o'sha hisobni
    buzardi. Bu yerda gate'dagi FAOL homiy kanali ishlatiladi — slot uchun
    to'lagan odam qo'shimcha ko'rinish oladi (ADR-002).

    Bir nechta slot bo'lsa birinchisi olinadi: caption chegarasi 1024 belgi
    va sarlavha ham shu yerdan joy oladi.
    """
    if not await container.settings.get_bool("ads.attach_to_media"):
        return ""
    channels = await container.gate.active_channels()
    if not channels:
        return ""
    first = channels[0]
    return t(
        "download.caption_sponsor",
        title=html.escape(first.title, quote=False),
        link=html.escape(first.invite_link, quote=True),
    )


def _titled_caption(
    t: BoundTranslator,
    title: str,
    bot_username: str,
    fallback: str,
    *,
    meta: str | None = None,
    tail: str = "",
) -> str:
    """Sarlavhani brend qatori bilan birlashtiradi.

    Sarlavha manbadan keladi, ya'ni ishonchsiz matn — HTML sifatida
    yuborilishidan oldin ekranlanadi. Sarlavha yo'q bo'lsa (yoki caption
    chegarasiga sig'masa) faqat brend qatori qoladi.
    """
    meta_suffix = f"\n{meta}" if meta else ""
    # Oxirgi qatorlar (homiy, chegara xabari) sarlavhadan OLDIN hisoblanadi:
    # ular qat'iy uzunlik, sarlavha esa qisqartirilishi mumkin. Teskarisi
    # bo'lsa homiy qatori kesilib, to'lagan odam yarim havola olardi.
    tail_suffix = f"\n\n{tail}" if tail else ""

    clean = (title or "").strip()
    if not clean and not meta:
        return f"{fallback}{tail_suffix}"

    overhead = len(
        t(
            "download.caption_titled",
            title="",
            meta=meta_suffix,
            bot_username=bot_username,
        )
    ) + len(tail_suffix)
    room = _CAPTION_LIMIT - overhead
    if room < 1 and clean:
        return f"{fallback}{tail_suffix}"

    if clean:
        if len(clean) > room:
            clean = clean[: max(room - 1, 0)].rstrip() + "…"
        title_esc = html.escape(clean, quote=False)
    else:
        title_esc = ""

    return (
        t(
            "download.caption_titled",
            title=title_esc,
            meta=meta_suffix,
            bot_username=bot_username,
        )
        + tail_suffix
    )


def _quoted_caption(
    t: BoundTranslator,
    text: str,
    bot_username: str,
    fallback: str,
    *,
    meta: str | None = None,
    tail: str = "",
) -> str:
    """Post matni to'liq, yig'iladigan iqtibos ichida; ostida meta va brend.

    Matnsiz post (faqat rasm yoki video) sarlavhasiz caption oladi: meta va
    brend qatori.

    Joy ANIQ hisoblanadi, chunki matn chegaragacha to'ldiriladi: Telegram
    entity'lar ajratilgandan keyingi matnning kod nuqtalarini sanaydi (tdlib
    `utf8_length`), teglarni emas. Qobiq bezalgan holda o'lchanadi —
    `RichEmojiMiddleware` uni yuborishda bezaydi; iqtibos ichi bezalmaydi.
    """
    clean = text.strip()
    meta_suffix = f"\n{meta}" if meta else ""
    tail_suffix = f"\n\n{tail}" if tail else ""
    shell = t("download.caption_quoted", text="", meta=meta_suffix, bot_username=bot_username)
    room = _CAPTION_LIMIT - _visible_len(decorate(shell + tail_suffix))
    if not clean or room < 2:
        return _titled_caption(t, "", bot_username, fallback, meta=meta, tail=tail)
    body = quote_text(clean, max_len=room)
    return (
        t("download.caption_quoted", text=body, meta=meta_suffix, bot_username=bot_username)
        + tail_suffix
    )


def _visible_len(text: str) -> int:
    """Telegram sanaydigan uzunlik: teglarsiz, HTML belgilari ochilgan holda."""
    return len(html.unescape(_TAG.sub("", text)))


class _CacheMeta(TypedDict):
    """`remember_file_id` ning metadata maydonlari.

    `dict[str, str | int | None]` bo'lganda `**` orqali uzatish tur
    tekshiruvidan o'tmasdi: mypy qaysi kalit qaysi parametrga tushishini
    bila olmaydi.
    """

    uploader: str | None
    uploader_id: str | None
    thumbnail_url: str | None
    view_count: int | None
    description: str | None
    like_count: int | None
    comment_count: int | None
    authors: tuple[str, ...]


def _cache_meta(item: DownloadResult) -> _CacheMeta:
    """Keshga yozish uchun metadata maydonlari."""
    return {
        "uploader": item.uploader,
        "uploader_id": item.uploader_id,
        "thumbnail_url": item.thumbnail_url,
        "view_count": item.view_count,
        "description": item.description,
        "like_count": item.like_count,
        "comment_count": item.comment_count,
        "authors": item.authors,
    }


#: Telegram keshdagi `file_id` ni rad etganda beradigan xabarlar.
#:
#: `file_id` abadiy emas: fayl Telegram serveridan yo'qolishi yoki
#: identifikator yaroqsiz bo'lib qolishi mumkin. Bunday yozuv keshda
#: qolsa, o'sha media UMRBOD buzuq bo'ladi — har so'rovda o'sha xato
#: qaytadi va hech narsa uni tuzatmaydi.
_STALE_FILE_ID = (
    "wrong file identifier",
    "wrong remote file identifier",
    "file_id",
    "file is temporarily unavailable",
    "file reference expired",
)


def _is_stale_file_id(exc: TelegramBadRequest) -> bool:
    """Xato keshdagi `file_id` eskirganini bildiradimi?"""
    message = str(exc).lower()
    return any(sign in message for sign in _STALE_FILE_ID)


async def _send_with_retry(call: Callable[[], Awaitable[_T]], *, attempts: int) -> _T:
    """Telegram tezlik chegarasiga tushsa kutib, qayta uradi.

    `TelegramRetryAfter` xatosi Telegram tomonidan qancha kutish kerakligini
    aytadi. Ilgari bu faqat reklama tarqatishda ishlov ko'rardi — video
    yuborish yo'lida esa yuklash tugagandan keyin, ya'ni eng qimmat nuqtada
    yiqilardi va foydalanuvchi hech narsa olmasdi.

    `TelegramNetworkError` ham shu yerda: 2026-09-09 da lokal Bot API
    serveri yuklash o'rtasida qulagan (SIGABRT) va ulanish uzilgan. Fayl
    yuklab bo'lingan, bazada `done` yozilgan, foydalanuvchida esa
    "Yuborilmoqda…" abadiy qotib qolgan. Uzilish qisqa muddatli bo'lgani
    uchun qayta urinish arziydi; barcha urinish tugasa xato yuqoriga
    chiqadi va chaqiruvchi foydalanuvchiga tushunarli xabar ko'rsatadi.
    """
    for attempt in range(1, attempts + 1):
        try:
            return await call()
        except TelegramRetryAfter as exc:
            if attempt >= attempts:
                raise
            logger.warning(
                "telegram_rate_limit_waiting",
                attempt=attempt,
                attempts=attempts,
                retry_after=exc.retry_after,
            )
            await asyncio.sleep(exc.retry_after)
        except TelegramNetworkError as exc:
            if attempt >= attempts:
                raise
            logger.warning(
                "network_error_retrying",
                attempt=attempt,
                attempts=attempts,
                error=str(exc),
            )
            await asyncio.sleep(attempt)
    raise AssertionError("yetib bo'lmaydigan tarmoq")  # pragma: no cover


async def _replace_notice(
    *,
    bot: Bot,
    chat_id: int,
    message_id: int,
    container: Container,
    item: DownloadResult,
    parsed: ParsedUrl,
    quality: str,
    caption: str,
) -> bool:
    """Kutish xabarini medianing o'ziga aylantiradi.

    Bot API 10.3 dan matn xabarini media bilan almashtirish mumkin. Bu yangi
    xabar yubormaydi: "yuklanmoqda" yozuvi turgan joyda videoga aylanadi.
    Bir vaqtda bir nechta havola yuborilganda muhim — javob o'z so'roviga
    yopishib qoladi, hammasi oxiriga tartibsiz to'planmaydi.

    Effekt bilan birga ishlamaydi: `editMessageMedia` da `message_effect_id`
    yo'q. Chaqiruvchi shuni tekshiradi.

    DIQQAT: `ui.send_effect_id` sukut bo'yicha to'ldirilgan, ya'ni standart
    sozlamada bu yo'l **ishlamaydi**. Bu buzuqlik emas — 2026-09-08 da
    ongli tanlangan: salyut effekti yetkazib berishga bayramona tus beradi.
    Yo'lni yoqish uchun `ui.send_effect_id` ni bo'sh qilish kifoya, kod
    o'zgartirilmaydi.
    """
    source: str | FSInputFile
    path: Path | None = None
    if item.file_id is not None:
        source = item.file_id
    elif item.file_path is not None:
        path = Path(item.file_path)
        source = FSInputFile(path, filename=path.name)
    else:  # pragma: no cover — mantiqan yetib bo'lmaydi
        return False

    media: InputMediaAudio | InputMediaVideo
    if item.media_type == "audio":
        media = InputMediaAudio(media=source, caption=caption, parse_mode="HTML", title=item.title)
    else:
        media = InputMediaVideo(
            media=source,
            caption=caption,
            parse_mode="HTML",
            duration=item.duration_s,
            width=item.width,
            height=item.height,
            cover=_cover(item),
            start_timestamp=parsed.start_s,
            show_caption_above_media=True,
            supports_streaming=True,
        )

    try:
        edited = await bot.edit_message_media(chat_id=chat_id, message_id=message_id, media=media)
    except TelegramAPIError as exc:
        # Xabar o'chirilgan yoki juda eski — oddiy yuborishga qaytamiz.
        logger.warning("wait_message_replace_failed", error=str(exc))
        return False

    if isinstance(edited, Message):
        sent = edited.video or edited.audio
        if sent is not None and item.file_id is None and item.cacheable:
            await container.downloads.remember_file_id(
                download_id=item.download_id,
                parsed=parsed,
                quality=quality,
                file_id=sent.file_id,
                file_unique_id=sent.file_unique_id,
                file_size=getattr(sent, "file_size", None),
                media_type=item.media_type,
                title=item.title,
                duration_s=item.duration_s,
                item_index=item.item_index,
                **_cache_meta(item),
            )

    if path is not None:
        await asyncio.to_thread(path.unlink, True)
    if item.cover_path is not None:
        await asyncio.to_thread(item.cover_path.unlink, True)
    return True


async def _send_single(
    *,
    bot: Bot,
    chat_id: int,
    container: Container,
    t: BoundTranslator,
    item: DownloadResult,
    parsed: ParsedUrl,
    quality: str,
    caption: str,
    attempts: int,
    effect_id: str,
    notice_message_id: int | None = None,
) -> bool:
    """Bitta media elementni yuboradi.

    Returns:
        Kutish xabari media bilan almashtirilgan bo'lsa `True` — u holda uni
        o'chirish shart emas, u allaqachon javobning o'zi.
    """
    if notice_message_id is not None and not effect_id:
        if await _replace_notice(
            bot=bot,
            chat_id=chat_id,
            message_id=notice_message_id,
            container=container,
            item=item,
            parsed=parsed,
            quality=quality,
            caption=caption,
        ):
            return True

    if item.file_id is not None:
        # Kesh hit: fayl Telegram serverida, qayta yuklanmaydi.
        file_id = item.file_id
        if item.media_type == "audio":
            await _send_with_effect(
                lambda effect: bot.send_audio(
                    chat_id=chat_id,
                    audio=file_id,
                    caption=caption,
                    parse_mode="HTML",
                    message_effect_id=effect,
                ),
                effect_id=effect_id,
                attempts=attempts,
            )
        elif item.media_type == "photo":
            await _send_with_effect(
                lambda effect: bot.send_photo(
                    chat_id=chat_id,
                    photo=file_id,
                    caption=caption,
                    parse_mode="HTML",
                    show_caption_above_media=True,
                    message_effect_id=effect,
                ),
                effect_id=effect_id,
                attempts=attempts,
            )
        else:
            await _send_with_effect(
                lambda effect: bot.send_video(
                    chat_id=chat_id,
                    video=file_id,
                    caption=caption,
                    parse_mode="HTML",
                    show_caption_above_media=True,
                    start_timestamp=parsed.start_s,
                    message_effect_id=effect,
                ),
                effect_id=effect_id,
                attempts=attempts,
            )
        return False

    if item.file_path is None:  # pragma: no cover — mantiqan yetib bo'lmaydi
        await bot.send_message(chat_id=chat_id, text=t("error.unknown"))
        return False

    path = Path(item.file_path)
    upload = FSInputFile(path, filename=path.name)

    media: Audio | PhotoSize | Video | None
    if item.media_type == "photo":
        # Rasm `video` sifatida ketsa Telegram uni 0 soniyalik klip qilib
        # ko'rsatadi — Pinterest pinida aynan shunday bo'lgan.
        sent = await _send_with_effect(
            lambda effect: bot.send_photo(
                chat_id=chat_id,
                photo=upload,
                caption=caption,
                parse_mode="HTML",
                show_caption_above_media=True,
                message_effect_id=effect,
            ),
            effect_id=effect_id,
            attempts=attempts,
        )
        # `Message.photo` — o'lchamlar RO'YXATI, bitta obyekt emas; keshga eng
        # kattasi yoziladi. Ilgari bu shox natijani umuman qaytarmasdi va
        # `return` bilan chiqib ketardi: rasm hech qachon keshlanmagan (har
        # so'rovda CDN'dan qayta yuklangan) va fayl diskda qolgan —
        # vaqtinchalik fayl supurgichi uni soatlardan keyin topardi.
        media = sent.photo[-1] if sent.photo else None
    elif item.media_type == "audio":
        sent = await _send_with_effect(
            lambda effect: bot.send_audio(
                chat_id=chat_id,
                audio=upload,
                caption=caption,
                parse_mode="HTML",
                title=item.title,
                performer=item.uploader,
                duration=item.duration_s,
                # Video muqovasi MP3 uchun ham ishlaydi: Telegram pleerida va
                # telefon musiqa ro'yxatida ko'rinadi. Ilgari audio muqovasiz
                # ketardi, holbuki fayl allaqachon yuklab olingan edi.
                thumbnail=_cover(item),
                message_effect_id=effect,
            ),
            effect_id=effect_id,
            attempts=attempts,
        )
        media = sent.audio
    else:  # video
        sent = await _send_with_effect(
            lambda effect: bot.send_video(
                chat_id=chat_id,
                video=upload,
                caption=caption,
                duration=item.duration_s,
                width=item.width,
                height=item.height,
                cover=_cover(item),
                start_timestamp=parsed.start_s,
                parse_mode="HTML",
                show_caption_above_media=True,
                supports_streaming=True,
                message_effect_id=effect,
            ),
            effect_id=effect_id,
            attempts=attempts,
        )
        media = sent.video

    if media is not None and item.cacheable:
        await container.downloads.remember_file_id(
            download_id=item.download_id,
            parsed=parsed,
            quality=quality,
            file_id=media.file_id,
            file_unique_id=media.file_unique_id,
            file_size=getattr(media, "file_size", None),
            media_type=item.media_type,
            title=item.title,
            duration_s=item.duration_s,
            item_index=item.item_index,
            **_cache_meta(item),
        )

    await asyncio.to_thread(path.unlink, True)
    if item.cover_path is not None:
        await asyncio.to_thread(item.cover_path.unlink, True)
    return False


async def _send_paid(
    *,
    bot: Bot,
    chat_id: int,
    container: Container,
    t: BoundTranslator,
    batch: DownloadBatch,
    parsed: ParsedUrl,
    quality: str,
    caption: str,
    stars: int,
) -> None:
    """Faylni Stars evaziga sotadi.

    Natija alohida, pullik keshga yoziladi — bepul so'rov uni ko'rmaydi,
    lekin ikkinchi xaridor uchun fayl qaytadan yuklanmaydi.
    """
    media: list[InputPaidMediaLivePhoto | InputPaidMediaPhoto | InputPaidMediaVideo] = []
    temp_paths: list[Path] = []
    for item in batch.items[:MAX_MEDIA_GROUP]:
        source: str | FSInputFile
        if item.file_id is not None:
            source = item.file_id
        elif item.file_path is not None:
            path = Path(item.file_path)
            temp_paths.append(path)
            source = FSInputFile(path, filename=path.name)
        else:  # pragma: no cover — mantiqan yetib bo'lmaydi
            continue
        # Karuselda rasm ham bo'ladi: uni video sifatida yuborish xato.
        media.append(
            InputPaidMediaPhoto(media=source)
            if item.media_type == "photo"
            else InputPaidMediaVideo(
                media=source, width=item.width, height=item.height, cover=_cover(item)
            )
        )

    if media:
        sent = await _send_with_retry(
            lambda: bot.send_paid_media(
                chat_id=chat_id,
                star_count=stars,
                media=media,
                caption=caption,
                parse_mode="HTML",
                # Narx payload oxirida: `PaidMediaPurchased` to'langan Stars
                # sonini bermaydi, daromadni yozish uchun esa u kerak.
                payload=f"{parsed.platform}:{parsed.media_id}:{quality}:{stars}"[:128],
            ),
            attempts=await container.settings.get_int("service.send_attempts"),
        )
        await _remember_paid(container, sent, batch, parsed, quality)

    for path in temp_paths:
        await asyncio.to_thread(path.unlink, True)
    for item in batch.items:
        if item.cover_path is not None:
            await asyncio.to_thread(item.cover_path.unlink, True)


async def _remember_paid(
    container: Container,
    sent: Message,
    batch: DownloadBatch,
    parsed: ParsedUrl,
    quality: str,
) -> None:
    """Sotilgan nusxaning `file_id` sini pullik keshga yozadi.

    Telegram pullik xabarda media'ni `paid_media` ichida qaytaradi. Ba'zi
    holatlarda (to'lanmagan xabar) u bo'sh bo'lishi mumkin — u holda kesh
    to'ldirilmaydi va keyingi sotuv qaytadan yuklaydi. Bu xato emas.
    """
    paid_media = getattr(sent.paid_media, "paid_media", None) if sent.paid_media else None
    if not paid_media:
        return
    for item, entry in zip(batch.items, paid_media, strict=False):
        photos = getattr(entry, "photo", None)
        media = getattr(entry, "video", None) or (photos[-1] if photos else None)
        if media is None:
            continue
        await container.downloads.remember_file_id(
            download_id=item.download_id,
            parsed=parsed,
            quality=quality,
            file_id=media.file_id,
            file_unique_id=media.file_unique_id,
            file_size=getattr(media, "file_size", None),
            media_type=item.media_type,
            title=item.title,
            duration_s=item.duration_s,
            item_index=item.item_index,
            is_paid=True,
            **_cache_meta(item),
        )


async def _send_group(
    *,
    bot: Bot,
    chat_id: int,
    container: Container,
    batch: DownloadBatch,
    parsed: ParsedUrl,
    quality: str,
    caption: str,
    attempts: int,
) -> None:
    """Karusel elementlarini media_group'lar bilan yuboradi.

    Telegram bitta guruhda 2 dan 10 tagacha qabul qiladi, Instagram karuseli
    esa 2024 dan 20 tagacha. Ilgari ortig'i jimgina kesilardi (`[:10]`).
    Guruhlar MUVOZANATLI bo'linadi: 11 ta [10, 1] emas, [6, 5] — bitta
    elementli guruhni Telegram rad etadi. Caption faqat birinchi guruhda.
    """
    temp_paths: list[Path] = []
    for chunk_no, chunk in enumerate(_balanced_chunks(batch.items, MAX_MEDIA_GROUP)):
        builder = MediaGroupBuilder(caption=caption if chunk_no == 0 else None)
        for item in chunk:
            if item.file_id is not None:
                _attach(builder, item.media_type, item.file_id)
            elif item.file_path is not None:
                path = Path(item.file_path)
                temp_paths.append(path)
                _attach(
                    builder,
                    item.media_type,
                    FSInputFile(path, filename=path.name),
                    width=item.width,
                    height=item.height,
                    cover=_cover(item),
                )

        sent = await _send_with_retry(
            partial(
                bot.send_media_group,
                chat_id=chat_id,
                media=list(builder.build()),  # builder faqat photo/video
            ),
            attempts=attempts,
        )

        if not batch.from_cache:
            for item, message in zip(chunk, sent, strict=False):
                media = message.video or (message.photo[-1] if message.photo else None)
                if media is None:
                    continue
                await container.downloads.remember_file_id(
                    download_id=item.download_id,
                    parsed=parsed,
                    quality=quality,
                    file_id=media.file_id,
                    file_unique_id=media.file_unique_id,
                    file_size=getattr(media, "file_size", None),
                    media_type=item.media_type,
                    title=item.title,
                    duration_s=item.duration_s,
                    item_index=item.item_index,
                    **_cache_meta(item),
                )

    for path in temp_paths:
        await asyncio.to_thread(path.unlink, True)
    for item in batch.items:
        if item.cover_path is not None:
            await asyncio.to_thread(item.cover_path.unlink, True)


def _balanced_chunks(items: list[_T], limit: int) -> list[list[_T]]:
    """Ro'yxatni `limit` dan oshmaydigan, deyarli teng bo'laklarga bo'ladi.

    11 -> [6, 5], 15 -> [8, 7], 20 -> [10, 10]. Oddiy `[:10]` bo'lish 11 ni
    [10, 1] qilardi, bitta elementli media_group esa Telegram'da xato.
    """
    if not items:
        return []
    count = -(-len(items) // limit)  # yuqoriga yaxlitlangan bo'lish
    size = -(-len(items) // count)
    return [items[i : i + size] for i in range(0, len(items), size)]


def _cover(item: DownloadResult) -> FSInputFile | None:
    """Muqova faylini Telegram uchun tayyorlaydi.

    Fayl yo'q bo'lsa `None` qaytadi va video muqovasiz ketadi — thumbnail
    bo'lmagani yuklashni to'xtatish uchun sabab emas.
    """
    if item.cover_path is None or not item.cover_path.exists():
        return None
    return FSInputFile(item.cover_path, filename=item.cover_path.name)


def _attach(
    builder: MediaGroupBuilder,
    media_type: str,
    media: str | FSInputFile,
    *,
    width: int | None = None,
    height: int | None = None,
    cover: FSInputFile | None = None,
) -> None:
    """Media_group'ga element qo'shadi (rasm yoki video)."""
    if media_type == "photo":
        builder.add_photo(media=media)
    else:
        builder.add_video(
            media=media,
            width=width,
            height=height,
            cover=cover,
        )


def _error_text(exc: TezSaverError, t: BoundTranslator, *, platforms: str = "") -> str:
    """Xatolikni foydalanuvchi tiliga aylantiradi.

    `platforms` — ba'zi matnlar qo'llab-quvvatlanadigan platformalar
    ro'yxatini so'raydi. Berilmasa shablon o'rniga qo'yilmay, foydalanuvchi
    xabarda `{platforms}` so'zini ko'rardi.
    """
    context = dict(exc.context)
    if platforms:
        context.setdefault("platforms", platforms)
    if exc.message_key == "error.rate_limited":
        context["seconds"] = round(float(context.get("retry_after", 0)), 1)
    if exc.message_key == "error.media_too_large":
        context["size"] = round(int(context.get("size", 0)) / 1_048_576, 1)
        context["limit"] = round(int(context.get("limit", 0)) / 1_048_576)
    context.setdefault("detail", exc.detail)
    return t(exc.message_key, **context)


async def handle_retry(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """`retry:{token}` — yiqilgan yuklashni qaytadan boshlaydi."""
    parts = (callback.data or "").split(":", 1)
    if len(parts) != 2 or not isinstance(callback.message, Message):
        await callback.answer()
        return

    store = PendingStore(container.redis)
    pending = await store.load(parts[1])
    if pending is None:
        await callback.answer(t("error.unknown"), show_alert=True)
        return
    await store.discard(parts[1])

    # Havola qaytadan tahlil qilinadi: qo'lda qurilgan `ParsedUrl` highlight'ning
    # "keshlanmaydi" bayrog'ini yo'qotib, qayta urinishda uni keshga yozardi.
    parsed = url_parser.parse(pending.url)
    await callback.answer()
    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=pending.quality or await container.settings.get_str("downloader.default_quality"),
        span=_pending_span(pending),
    )


async def handle_demo(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """`/start` ekranidagi "namunani ko'rish" tugmasi.

    Namuna gate'dan o'tkazilmaydi: bu botning nima qilishini **ko'rsatuvchi**
    harakat, va birinchi tanishuvda to'siq qo'yish uni ma'nosiz qiladi. Birinchi
    bosishdan keyin fayl keshda qoladi, ya'ni keyingilari `file_id` bilan
    darhol va bepul keladi.
    """
    if not isinstance(callback.message, Message):
        await callback.answer()
        return

    url = (await container.settings.get_str("ui.demo_url")).strip()
    if not url:
        await callback.answer()
        return

    try:
        parsed = url_parser.parse(url)
    except TezSaverError:
        logger.warning("sample_link_invalid", url=url)
        await callback.answer(t("error.unknown"), show_alert=True)
        return

    await callback.answer()
    notice = await callback.message.answer(t("download.detecting"))
    await _run_download(
        notice=notice,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=await container.settings.get_str("downloader.default_quality"),
    )


async def handle_paid_choice(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    t: BoundTranslator,
) -> None:
    """`pay:{token}:{quality}` — foydalanuvchi Stars evaziga olishni tanladi.

    Sifat bo'sh bo'lsa (gate ekranidan kelgan) saqlangan so'rovdagi sifat
    ishlatiladi. To'lov `sendPaidMedia` ichida bo'lib o'tadi: fayl blur bilan
    yuboriladi va to'langach o'sha joyda ochiladi.
    """
    parts = (callback.data or "").split(":", 2)
    if len(parts) != 3 or not isinstance(callback.message, Message):
        await callback.answer()
        return
    _, token, quality = parts

    stars = await container.paid_media.price()
    if stars <= 0:
        await callback.answer(t("paid.unavailable"), show_alert=True)
        return

    store = PendingStore(container.redis)
    pending = await store.load(token)
    if pending is None:
        await callback.answer(t("error.unknown"), show_alert=True)
        return
    await store.discard(token)

    quality = (
        quality or pending.quality or await container.settings.get_str("downloader.default_quality")
    )
    parsed = ParsedUrl(
        platform=pending.platform,
        media_id=pending.media_id,
        canonical_url=url_parser.parse(pending.url).canonical_url,
        original_url=pending.url,
    )
    await callback.answer()
    await _run_download(
        notice=callback.message,
        container=container,
        user=user,
        is_pro=is_pro,
        t=t,
        parsed=parsed,
        quality=quality,
        paid_stars=stars,
        span=_pending_span(pending),
    )


async def handle_paid_purchase(purchase: PaidMediaPurchased, container: Container) -> None:
    """To'lov amalga oshgach yozib qo'yadi.

    Faylni qayta yuborish shart emas — `sendPaidMedia` uni o'z joyida ochadi.
    Bu yerdagi yagona ish daromadni qayd etish: aks holda admin panelidagi
    Stars raqami bu sotuvlarni ko'rmaydi.
    """
    await container.payments.record_paid_media(
        tg_id=purchase.from_user.id, payload=purchase.paid_media_payload
    )


async def log_unhandled_link(message: Message) -> None:
    """Havolali xabar hech qanday handler'ga tushmagan bo'lsa yozib qo'yadi.

    Bugungi to'rtta nuqsonning ikkitasi aynan shu shaklda edi: filtr mos
    kelmadi, handler chaqirilmadi, xato chiqmadi. Foydalanuvchi uchun bu
    botning o'chiqligidan farq qilmaydi va aniqlanmasa oylab yashirinadi.

    Bu handler `handle_link` dan **keyin** ro'yxatga olinadi, ya'ni faqat
    o'sha uni olmagan holatda ishlaydi. Havolasiz xabarlar bu yerga
    umuman yetmaydi.
    """
    urls = url_parser.find_urls(f"{message.text or ''}\n{message.caption or ''}")
    if urls:
        logger.warning("link_message_unanswered", url=urls[0][:100])


def build_router() -> Router:
    """`download` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="download")
    # `RegexpMode.SEARCH` shart: `regexp()` sukut bo'yicha `re.match`
    # ishlatadi, ya'ni havola satr **boshida** turishini talab qiladi. Usiz
    # "Mana: https://..." kabi eng oddiy xabar jimgina javobsiz qolardi.
    #
    # Caption ham tekshiriladi: forward qilingan postda havola aynan o'sha
    # yerda bo'ladi va `F.text` uni umuman ko'rmaydi.
    # `(?i)`: Telegram foydalanuvchi yozganini o'zgartirmaydi, ya'ni
    # `HTTPS://` katta harfda ham kelishi mumkin.
    link = r"(?i)https?://"
    # Guruhda ham ishlaydi (2026-09-10 qarori, ADR-022): havola ko'rinsa
    # bot uni o'zi yuklab beradi, `/dl` yozish shart emas. Gate va shaxsiy
    # limit `DownloadService.execute()` ichida qoladi, guruhga esa alohida
    # kunlik chegara qo'yiladi (`limits.group_daily_downloads`).
    router.message.register(
        handle_link,
        F.text.regexp(link, mode=RegexpMode.SEARCH)
        | F.caption.regexp(link, mode=RegexpMode.SEARCH),
    )
    # Yalang username: `texno__bazzar` yoki `@user`. Filtr kengroq —
    # `salom` ham tushadi, lekin handler `instagram_handle` rad etsa jim.
    # Faqat shaxsiy chat: guruhda bu so'zlar suhbatning o'zi.
    router.message.register(
        handle_instagram_handle,
        F.chat.type == ChatType.PRIVATE,
        F.text.regexp(r"^@?[A-Za-z0-9_](?:[A-Za-z0-9._]{0,28}[A-Za-z0-9_])?$"),
    )
    router.message.register(
        log_unhandled_link,
        F.text.contains("http") | F.caption.contains("http"),
    )
    router.message.register(handle_dl_command, Command("dl"))
    router.callback_query.register(handle_gate_check, F.data.startswith("gate:check:"))
    router.callback_query.register(handle_redownload, F.data.startswith("re:"))
    router.callback_query.register(handle_quality_choice, F.data.startswith("dl:"))
    router.callback_query.register(handle_paid_choice, F.data.startswith("pay:"))
    router.callback_query.register(handle_demo, F.data == "demo:play")
    router.callback_query.register(handle_retry, F.data.startswith("retry:"))
    router.purchased_paid_media.register(handle_paid_purchase)
    return router
