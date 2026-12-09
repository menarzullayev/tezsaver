"""Reklama tarqatish — admin buyruqlari va inline UI."""

from __future__ import annotations

import asyncio
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import structlog
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.infrastructure.container import Container
from app.modules.broadcast.infrastructure.model import CampaignStatus, ContentType, RecurringKind
from app.modules.broadcast.infrastructure.pipeline.segment import Segment
from app.modules.broadcast.presentation.keyboards import (
    _cancel_only,
    campaign_detail,
    campaigns_list,
    drafts_list,
    main_menu,
    preview_actions,
    segment_picker,
)
from app.shared.i18n.catalog import CATALOG
from app.shared.i18n.translator import BoundTranslator
from app.shared.utils.message_html import command_payload_html, reply_html

logger = structlog.get_logger(__name__)

_PREVIEW_MAX = 400


class BroadcastStates(StatesGroup):
    """Inline wizard holatlari."""

    waiting_content = State()
    waiting_confirm = State()


async def _send_export(
    message: Message, container: Container, campaign_id: int, t: BoundTranslator
) -> None:
    """Kampaniya hisobotini CSV fayl sifatida yuboradi.

    Fayl vaqtinchalik katalogga yoziladi va `FSInputFile` bilan diskdan
    oqim orqali yuboriladi. Ilgari butun CSV xotirada qurilardi: 1M
    yetkazish yozuvida +429 MB, 10M da ~4.3 GB (miqyos.md) — ya'ni katta
    kampaniyada bu tugma botni o'ldirardi.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"broadcast_{campaign_id}.csv"
        await container.broadcast.export_csv(campaign_id, path)
        await message.answer_document(
            FSInputFile(path, filename=path.name),
            caption=t("admin.broadcast_export_done", id=campaign_id),
        )


def _parse_flags(args: str) -> tuple[dict[str, str], str]:
    flags: dict[str, str] = {}
    parts: list[str] = []
    bare_flags = frozenset({"announce", "test", "pro"})
    for piece in args.split():
        if piece.startswith("--"):
            if "=" in piece:
                key, val = piece[2:].split("=", 1)
                flags[key] = val
            else:
                flags[piece[2:]] = "true"
        elif piece.startswith("-") and len(piece) > 1:
            flags[piece[1:]] = "true"
        elif piece in bare_flags:
            flags[piece] = "true"
        else:
            parts.append(piece)
    return flags, " ".join(parts)


def _segment_from_flags(flags: dict[str, str]) -> Segment:
    return Segment(
        language=flags.get("segment") or flags.get("lang"),
        active_within_days=int(flags["active"]) if flags.get("active") else None,
        platform=flags.get("platform"),
        utm_source=flags.get("utm"),
        has_referrals={"true": True, "false": False}.get(flags.get("referrals", "")),
    )


def _segment_from_key(key: str) -> tuple[Segment, bool]:
    """Callback `bc:seg:*` dan segment.

    Til kodlari sanab o'tilmaydi: katalogda bori — til, qolgani maxsus
    kalit. Shu tufayli yangi til qo'shilganda bu funksiyaga tegilmaydi.
    """
    match key:
        case "7d":
            return Segment(active_within_days=7), False
        case "pro":
            return Segment(), True
        case _ if key in CATALOG:
            return Segment(language=key), False
        case _:
            return Segment(), False


def _segment_label(t: BoundTranslator, segment: Segment, *, include_pro: bool) -> str:
    if include_pro:
        return t("admin.bc_seg_pro")
    if segment.language:
        return str(CATALOG.get(segment.language, {}).get("lang.name", segment.language))
    if segment.active_within_days:
        return t("admin.bc_seg_active7")
    return t("admin.bc_seg_all")


def _button_markup(flags: dict[str, str]) -> str | None:
    raw = flags.get("button")
    if not raw or "|" not in raw:
        return None
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    label, url = raw.split("|", 1)
    builder = InlineKeyboardBuilder()
    builder.button(text=label, url=url.strip())
    builder.button(text="✓", callback_data="ad:0:click")
    return builder.as_markup().model_dump_json()


async def _menu_text(container: Container, t: BoundTranslator) -> str:
    """Menyu sarlavhasi — auditoriya soni matn ichida."""
    audience = await container.broadcast.audience_size()
    return t("admin.bc_menu_intro", count=audience)


async def _send_menu(message: Message, container: Container, t: BoundTranslator) -> None:
    text = await _menu_text(container, t)
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu(t))


async def _edit_menu(callback: CallbackQuery, container: Container, t: BoundTranslator) -> None:
    if not isinstance(callback.message, Message):
        return
    text = await _menu_text(container, t)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu(t))


def _extract_content(message: Message) -> tuple[str | None, ContentType, tuple[int, int] | None]:
    """Matn yoki media copy manbasini ajratadi."""
    if message.reply_to_message is not None:
        text = reply_html(message).strip()
        if (
            message.reply_to_message.photo
            or message.reply_to_message.video
            or message.reply_to_message.document
        ):
            src = message.reply_to_message
            return text or None, ContentType.COPY, (src.chat.id, src.message_id)
        return text or None, ContentType.TEXT, None

    if message.photo or message.video or message.document or message.animation:
        text = (message.caption or message.text or "").strip()
        return text or None, ContentType.COPY, (message.chat.id, message.message_id)

    text = (message.text or "").strip()
    if text.startswith("/"):
        return None, ContentType.TEXT, None
    return text or None, ContentType.TEXT, None


async def start_broadcast(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
    state: FSMContext,
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return

    raw_args = (command.args or "").strip()
    flags, parsed_text = _parse_flags(raw_args)
    payload_html = command_payload_html(message).strip()
    if payload_html:
        html_flags, text_from_html = _parse_flags(payload_html)
        flags.update(html_flags)
        text = text_from_html or parsed_text
    else:
        text = parsed_text
    if not text and message.reply_to_message is not None:
        text = reply_html(message).strip()

    if not text and message.reply_to_message is None and not raw_args:
        if not await container.settings.get_bool("ads.enabled"):
            await message.answer(t("admin.broadcast_disabled"))
            return
        await state.clear()
        await _send_menu(message, container, t)
        return

    if not text and message.reply_to_message is None:
        await message.answer(t("admin.broadcast_usage"), parse_mode="HTML")
        return

    if not await container.settings.get_bool("ads.enabled"):
        await message.answer(t("admin.broadcast_disabled"))
        return

    segment = _segment_from_flags(flags)
    is_test = flags.get("test") == "true"
    include_pro = flags.get("pro") == "true"
    skip_cap = flags.get("announce") == "true"

    copy_from: tuple[int, int] | None = None
    content_type = ContentType.TEXT
    if message.reply_to_message:
        copy_from = (message.reply_to_message.chat.id, message.reply_to_message.message_id)
        content_type = ContentType.COPY

    if is_test:
        if message.bot is None:
            return
        ok = await container.broadcast.send_test(
            message.bot,
            admin_tg_id=message.from_user.id if message.from_user else 0,
            text=text,
        )
        await message.answer(t("admin.broadcast_test_ok" if ok else "admin.broadcast_test_fail"))
        return

    await _launch_campaign(
        message.bot,
        container,
        chat_id=message.chat.id,
        admin_tg_id=message.from_user.id if message.from_user else 0,
        text=text if content_type == ContentType.TEXT else None,
        segment=segment,
        include_pro=include_pro,
        skip_cap=skip_cap,
        content_type=content_type,
        copy_from=copy_from,
        reply_markup_json=_button_markup(flags),
        recurring=flags.get("recurring", RecurringKind.NONE),
        variant_a=flags.get("ab_a"),
        variant_b=flags.get("ab_b"),
        t=t,
    )


async def _launch_campaign(
    bot: Bot | None,
    container: Container,
    *,
    chat_id: int,
    admin_tg_id: int,
    text: str | None,
    segment: Segment,
    include_pro: bool,
    skip_cap: bool,
    content_type: str,
    copy_from: tuple[int, int] | None,
    reply_markup_json: str | None = None,
    recurring: str = RecurringKind.NONE,
    variant_a: str | None = None,
    variant_b: str | None = None,
    t: BoundTranslator,
) -> None:
    audience = await container.broadcast.audience_size(segment=segment, include_pro=include_pro)
    if bot is None:
        return
    await bot.send_message(chat_id=chat_id, text=t("admin.broadcast_started", count=audience))

    campaign = await container.broadcast.campaigns.create(
        created_by_tg_id=admin_tg_id,
        content_text=text,
        segment=segment,
        include_pro=include_pro,
        skip_frequency_cap=skip_cap,
        content_type=content_type,
        copy_from_chat_id=copy_from[0] if copy_from else None,
        copy_message_id=copy_from[1] if copy_from else None,
        reply_markup_json=reply_markup_json,
        recurring=recurring,
        variant_a_text=variant_a,
        variant_b_text=variant_b,
    )

    enqueued = await container.queue.enqueue("broadcast_task", campaign_id=campaign.id)
    if enqueued is not None:
        await bot.send_message(
            chat_id=chat_id, text=t("admin.broadcast_queued", id=campaign.id, job=enqueued.job_id)
        )
        return

    task = asyncio.create_task(
        _run_campaign(bot, container, chat_id=chat_id, campaign_id=campaign.id, t=t)
    )
    container.background.add(task)
    task.add_done_callback(container.background.discard)


async def _run_campaign(
    bot: Bot, container: Container, *, chat_id: int, campaign_id: int, t: BoundTranslator
) -> None:
    try:
        result = await container.broadcast.run_campaign(bot, campaign_id)
    except Exception:
        logger.exception("broadcast_unexpected_error")
        await bot.send_message(chat_id=chat_id, text=t("error.unknown"))
        return

    await bot.send_message(
        chat_id=chat_id,
        text=t(
            "admin.broadcast_done",
            sent=result.sent,
            total=result.total,
            blocked=result.blocked,
            limited=result.skipped_limit + result.skipped_weekly,
            failed=result.failed,
        ),
        parse_mode="HTML",
    )


async def ui_callback(
    callback: CallbackQuery,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
    state: FSMContext,
) -> None:
    """Barcha `bc:*` inline tugmalar."""
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return

    data = callback.data or ""
    if data == "bc:menu":
        await state.clear()
        await _edit_menu(callback, container, t)
        await callback.answer()
        return

    if data == "bc:new":
        if not await container.settings.get_bool("ads.enabled"):
            await callback.answer(t("admin.broadcast_disabled"), show_alert=True)
            return
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                t("admin.bc_pick_segment"),
                parse_mode="HTML",
                reply_markup=segment_picker(t, await container.users.language_counts()),
            )
        await callback.answer()
        return

    if data.startswith("bc:seg:"):
        key = data.rsplit(":", 1)[-1]
        segment, include_pro = _segment_from_key(key)
        await state.update_data(
            segment_json=segment.to_json(),
            include_pro=include_pro,
            segment_label=_segment_label(t, segment, include_pro=include_pro),
        )
        await state.set_state(BroadcastStates.waiting_content)
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                t(
                    "admin.bc_send_content",
                    segment=_segment_label(t, segment, include_pro=include_pro),
                ),
                parse_mode="HTML",
                reply_markup=_cancel_only(t),
            )
        await callback.answer()
        return

    if data == "bc:view:stats":
        recent = await container.broadcast.campaigns.list_recent(5)
        lines = [t("admin.broadcast_analytics_header")]
        for c in recent:
            stats = await container.broadcast.analytics(c.id)
            lines.append(
                f"#{c.id}: {stats.get('sent', 0)}/{stats.get('total', 0)} · "
                f"CTR {stats.get('ctr', 0)}%"
            )
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                "\n".join(lines) or "—",
                parse_mode="HTML",
                reply_markup=main_menu(t),
            )
        await callback.answer()
        return

    if data == "bc:view:camps":
        recent = await container.broadcast.campaigns.list_recent(5)
        lines = [t("admin.broadcast_status_header")]
        for c in recent:
            st = (
                await container.broadcast.get_state(c.id)
                if c.status == CampaignStatus.RUNNING
                else c.status
            )
            lines.append(f"#{c.id} · {st} · {c.sent}/{c.total}")
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                "\n".join(lines),
                parse_mode="HTML",
                reply_markup=campaigns_list(t, recent),
            )
        await callback.answer()
        return

    if data == "bc:view:drafts":
        drafts = await container.broadcast.campaigns.list_drafts()
        text = t("admin.broadcast_drafts_header")
        if not drafts:
            text = t("admin.broadcast_drafts_empty")
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=drafts_list(t, drafts) if drafts else main_menu(t),
            )
        await callback.answer()
        return

    if data == "bc:view:help":
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                t("admin.bc_help"),
                parse_mode="HTML",
                reply_markup=main_menu(t),
            )
        await callback.answer()
        return

    if data.startswith("bc:cmp:"):
        await _handle_campaign_action(callback, container, t, data)
        return

    if data.startswith("bc:drft:"):
        draft_id = int(data.rsplit(":", 1)[-1])
        draft = next(
            (d for d in await container.broadcast.campaigns.list_drafts() if d.id == draft_id),
            None,
        )
        if draft is None:
            await callback.answer(t("admin.broadcast_not_found"), show_alert=True)
            return
        segment = Segment.from_json(draft.segment_json or "{}")
        await state.update_data(
            segment_json=segment.to_json(),
            include_pro=False,
            segment_label=draft.name,
            content_text=draft.content_text,
            content_type=ContentType.TEXT,
        )
        await state.set_state(BroadcastStates.waiting_confirm)
        audience = await container.broadcast.audience_size(segment=segment)
        preview = (draft.content_text or "")[:_PREVIEW_MAX]
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                t("admin.bc_preview", segment=draft.name, audience=audience, text=preview),
                parse_mode="HTML",
                reply_markup=preview_actions(t, audience=audience),
            )
        await callback.answer()
        return

    if data.startswith("bc:act:"):
        await _handle_preview_action(callback, container, is_admin, t, state, data)
        return

    await callback.answer()


async def _handle_campaign_action(
    callback: CallbackQuery, container: Container, t: BoundTranslator, data: str
) -> None:
    parts = data.split(":")
    if len(parts) < 4:
        await callback.answer()
        return
    campaign_id = int(parts[2])
    action = parts[3]
    campaign = await container.broadcast.campaigns.get(campaign_id)
    if campaign is None:
        await callback.answer(t("admin.broadcast_not_found"), show_alert=True)
        return

    if action == "v":
        state = (
            await container.broadcast.get_state(campaign_id)
            if campaign.status == CampaignStatus.RUNNING
            else campaign.status
        )
        stats = await container.broadcast.analytics(campaign_id)
        text = t(
            "admin.bc_campaign_card",
            id=campaign_id,
            state=state,
            sent=campaign.sent,
            total=campaign.total,
            ctr=stats.get("ctr", 0),
        )
        if isinstance(callback.message, Message):
            await callback.message.edit_text(
                text,
                parse_mode="HTML",
                reply_markup=campaign_detail(t, campaign_id, state=str(state)),
            )
        await callback.answer()
        return

    if action == "p":
        await container.broadcast.pause(campaign_id)
        await callback.answer(t("admin.bc_paused"))
    elif action == "r":
        await container.broadcast.resume(campaign_id)
        await callback.answer(t("admin.bc_resumed"))
    elif action == "s":
        await container.broadcast.cancel(campaign_id)
        await callback.answer(t("admin.bc_stopped"))
    elif action == "x":
        if isinstance(callback.message, Message) and callback.message.bot is not None:
            await _send_export(callback.message, container, campaign_id, t)
        await callback.answer()
        return
    else:
        await callback.answer()


async def _handle_preview_action(
    callback: CallbackQuery,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
    state: FSMContext,
    data: str,
) -> None:
    action = data.rsplit(":", 1)[-1]
    payload = await state.get_data()

    if action == "cancel":
        await state.clear()
        await _edit_menu(callback, container, t)
        await callback.answer()
        return

    content_text = payload.get("content_text")
    content_type = payload.get("content_type", ContentType.TEXT)
    if not content_text and content_type != ContentType.COPY:
        await callback.answer(t("admin.bc_no_content"), show_alert=True)
        return

    segment = Segment.from_json(payload.get("segment_json", "{}"))
    include_pro = bool(payload.get("include_pro"))
    copy_from = None
    if payload.get("copy_from_chat_id"):
        copy_from = (payload["copy_from_chat_id"], payload["copy_message_id"])

    if action == "test":
        if callback.message is None or callback.message.bot is None:
            await callback.answer()
            return
        ok = await container.broadcast.send_test(
            callback.message.bot,
            admin_tg_id=callback.from_user.id if callback.from_user else 0,
            text=content_text or t("admin.bc_media_preview"),
            copy_from=copy_from,
        )
        await callback.answer(t("admin.broadcast_test_ok" if ok else "admin.broadcast_test_fail"))
        return

    if action == "save":
        name = f"draft-{datetime.now(UTC).strftime('%m%d-%H%M')}"
        await container.broadcast.campaigns.save_draft(
            name=name,
            content_text=content_text or "",
            segment=segment,
            created_by_tg_id=callback.from_user.id if callback.from_user else 0,
        )
        await state.clear()
        await callback.answer(t("admin.broadcast_draft_saved", id=0, name=name))
        await _edit_menu(callback, container, t)
        return

    if action == "send":
        skip_cap = False
    elif action == "announce":
        skip_cap = True
        action = "send"
    else:
        skip_cap = False

    if action == "send":
        if callback.message is None or callback.message.bot is None:
            await callback.answer()
            return
        await state.clear()
        await callback.answer(t("admin.bc_sending"))
        await _launch_campaign(
            callback.message.bot,
            container,
            chat_id=callback.message.chat.id,
            admin_tg_id=callback.from_user.id if callback.from_user else 0,
            text=content_text if payload.get("content_type") == ContentType.TEXT else None,
            segment=segment,
            include_pro=include_pro,
            skip_cap=skip_cap,
            content_type=payload.get("content_type", ContentType.TEXT),
            copy_from=copy_from,
            t=t,
        )


async def receive_content(
    message: Message,
    state: FSMContext,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Wizard: matn yoki media qabul qilish."""
    if not is_admin:
        return

    text, content_type, copy_from = _extract_content(message)
    if text is None and content_type != ContentType.COPY:
        await message.answer(t("admin.bc_send_content_hint"), parse_mode="HTML")
        return

    payload = await state.get_data()
    segment = Segment.from_json(payload.get("segment_json", "{}"))
    include_pro = bool(payload.get("include_pro"))
    audience = await container.broadcast.audience_size(segment=segment, include_pro=include_pro)

    preview = (text or t("admin.bc_media_preview"))[:_PREVIEW_MAX]
    await state.update_data(
        content_text=text,
        content_type=content_type,
        copy_from_chat_id=copy_from[0] if copy_from else None,
        copy_message_id=copy_from[1] if copy_from else None,
    )
    await state.set_state(BroadcastStates.waiting_confirm)
    await message.answer(
        t(
            "admin.bc_preview",
            segment=payload.get("segment_label", "—"),
            audience=audience,
            text=preview,
        ),
        parse_mode="HTML",
        reply_markup=preview_actions(t, audience=audience),
    )


async def show_wizard(
    callback: CallbackQuery,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
    state: FSMContext,
) -> None:
    if not is_admin:
        await callback.answer(t("admin.denied"), show_alert=True)
        return
    if not await container.settings.get_bool("ads.enabled"):
        await callback.answer(t("admin.broadcast_disabled"), show_alert=True)
        return
    await state.clear()
    await _edit_menu(callback, container, t)
    await callback.answer()


# --- Legacy buyruqlar (CLI / API) ---


async def broadcast_status(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    args = (message.text or "").split(maxsplit=1)
    if len(args) < 2:
        recent = await container.broadcast.campaigns.list_recent(3)
        lines = [t("admin.broadcast_status_header")]
        for c in recent:
            st = (
                await container.broadcast.get_state(c.id)
                if c.status == CampaignStatus.RUNNING
                else c.status
            )
            lines.append(f"#{c.id} {st}: {c.sent}/{c.total}")
        await message.answer("\n".join(lines))
        return
    campaign_id = int(args[1])
    campaign = await container.broadcast.campaigns.get(campaign_id)
    if campaign is None:
        await message.answer(t("admin.broadcast_not_found"))
        return
    st = await container.broadcast.get_state(campaign_id)
    await message.answer(
        t(
            "admin.broadcast_status_detail",
            id=campaign_id,
            state=st,
            sent=campaign.sent,
            total=campaign.total,
        )
    )


async def broadcast_pause(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    await broadcast_control(message, container, is_admin, t, action="pause")


async def broadcast_resume(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    await broadcast_control(message, container, is_admin, t, action="resume")


async def broadcast_stop(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    await broadcast_control(message, container, is_admin, t, action="stop")


async def broadcast_control(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator, action: str
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(t("admin.broadcast_control_usage", action=action))
        return
    campaign_id = int(parts[1])
    if action == "pause":
        await container.broadcast.pause(campaign_id)
    elif action == "resume":
        await container.broadcast.resume(campaign_id)
    else:
        await container.broadcast.cancel(campaign_id)
    await message.answer(t("admin.broadcast_control_done", action=action, id=campaign_id))


async def broadcast_export(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer(t("admin.broadcast_export_usage"))
        return
    campaign_id = int(parts[1])
    await _send_export(message, container, campaign_id, t)


async def broadcast_stat(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        recent = await container.broadcast.campaigns.list_recent(5)
        lines = [t("admin.broadcast_analytics_header")]
        for c in recent:
            stats = await container.broadcast.analytics(c.id)
            lines.append(
                f"#{c.id}: {stats.get('sent', 0)}/{stats.get('total', 0)} CTR {stats.get('ctr', 0)}%"
            )
        await message.answer("\n".join(lines))
        return
    stats = await container.broadcast.analytics(int(parts[1]))
    await message.answer(
        t(
            "admin.broadcast_analytics_detail",
            sent=stats.get("sent", 0),
            total=stats.get("total", 0),
            rate=stats.get("delivery_rate", 0),
            clicks=stats.get("clicks", 0),
            ctr=stats.get("ctr", 0),
        )
    )


async def _admin_timezone(container: Container) -> ZoneInfo:
    """Admin kiritgan vaqt qaysi mintaqada o'qilishi kerak.

    Sokin soatlar allaqachon `ads.default_timezone` ni hisobga oladi
    (`campaign.py`), rejalashtirish esa 2026-09-10 gacha kiritilgan
    vaqtni UTC deb muhrlardi. Toshkentda bu har bir kampaniyani **besh
    soat kech** yuborardi va admin buni faqat kampaniya ketmaganida
    bilardi — jonli sinovda aynan shunday bo'ldi.
    """
    name = (await container.settings.get_str("ads.default_timezone")).strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("unknown_timezone_using_utc", timezone_name=name)
        return ZoneInfo("UTC")


async def broadcast_schedule(
    message: Message, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    parts = (message.text or "").split(maxsplit=3)
    if len(parts) < 4:
        await message.answer(t("admin.broadcast_schedule_usage"))
        return
    tz = await _admin_timezone(container)
    local = datetime.strptime(f"{parts[1]} {parts[2]}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    when = local.astimezone(UTC)
    text = parts[3]
    campaign = await container.broadcast.create_scheduled(
        admin_tg_id=message.from_user.id if message.from_user else 0,
        text=text,
        scheduled_at=when,
    )
    # Tasdiqda MAHALLIY vaqt ko'rsatiladi — admin nima yozgan bo'lsa,
    # o'shani qaytib ko'rishi kerak.
    await message.answer(t("admin.broadcast_scheduled", id=campaign.id, when=local.isoformat()))


async def broadcast_draft_save(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    args = (command.args or "").strip()
    if not args or " " not in args:
        await message.answer(t("admin.broadcast_draft_usage"))
        return
    name, _, body = args.partition(" ")
    draft = await container.broadcast.campaigns.save_draft(
        name=name,
        content_text=body,
        segment=Segment(),
        created_by_tg_id=message.from_user.id if message.from_user else 0,
    )
    await message.answer(t("admin.broadcast_draft_saved", id=draft.id, name=name))


async def broadcast_api_launch(
    message: Message,
    command: CommandObject,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    parts = (command.args or "").split()
    if len(parts) < 3 or parts[0] != "launch":
        # Ko'rsatma faqat adminga. Begona odamga javob berish buyruq
        # shaklini oshkor qiladi va token tanlashda javoblar farqi
        # yo'l-yo'riq bo'lib xizmat qilardi.
        if is_admin:
            await message.answer(t("admin.broadcast_api_usage"))
        return
    token, campaign_id_str = parts[1], parts[2]
    if not await container.broadcast.campaigns.validate_api_token(token):
        if is_admin:
            await message.answer(t("admin.denied"))
        return
    if not campaign_id_str.isdigit():
        await message.answer(t("admin.broadcast_api_usage"))
        return
    campaign_id = int(campaign_id_str)
    await container.broadcast.campaigns.enqueue_api(container.redis, campaign_id)
    await message.answer(t("admin.broadcast_api_queued", id=campaign_id))


async def stop_ads(message: Message, container: Container, t: BoundTranslator) -> None:
    tg_id = message.from_user.id if message.from_user else 0
    if await container.broadcast.opt_out(tg_id):
        await message.answer(t("user.ads_opt_out_ok"))
    else:
        await message.answer(t("error.unknown"))


async def ad_click(callback: CallbackQuery, container: Container) -> None:
    if callback.data is None or not callback.data.startswith("ad:"):
        return
    parts = callback.data.split(":", 2)
    if len(parts) < 3:
        return
    campaign_id = int(parts[1])
    action = parts[2]
    user_id = callback.from_user.id if callback.from_user else 0
    await container.broadcast.campaigns.record_click(campaign_id, user_id, action)
    await callback.answer("✓")


def build_router() -> Router:
    router = Router(name="broadcast")
    router.message.register(start_broadcast, Command("reklama"))
    router.message.register(receive_content, StateFilter(BroadcastStates.waiting_content))
    router.message.register(broadcast_status, Command("reklama_status"))
    router.message.register(broadcast_pause, Command("reklama_pause"))
    router.message.register(broadcast_resume, Command("reklama_resume"))
    router.message.register(broadcast_stop, Command("reklama_stop"))
    router.message.register(broadcast_export, Command("reklama_export"))
    router.message.register(broadcast_stat, Command("reklama_stat"))
    router.message.register(broadcast_schedule, Command("reklama_schedule"))
    router.message.register(broadcast_draft_save, Command("reklama_draft"))
    router.message.register(broadcast_api_launch, Command("reklama_api"))
    router.message.register(stop_ads, Command("stop_ads"))
    router.callback_query.register(show_wizard, F.data == "adm:broadcast")
    router.callback_query.register(ui_callback, F.data.startswith("bc:"))
    router.callback_query.register(ad_click, F.data.startswith("ad:"))
    return router
