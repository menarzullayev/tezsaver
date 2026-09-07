"""Asosiy buyruqlar: /start, /help va til tanlash."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, ChatMemberUpdated, LinkPreviewOptions, Message
from loguru import logger

from app.config.registry import PLATFORM_LABELS
from app.core.container import Container
from app.i18n.catalog import CATALOG
from app.i18n.translator import BoundTranslator
from app.keyboards.common import invite_keyboard, language_keyboard, start_keyboard
from app.models.user import User

#: `/start ref_123456` — taklif havolasi.
_REFERRAL = re.compile(r"^ref_(\d{5,15})$")


async def handle_start(
    message: Message,
    command: CommandObject,
    container: Container,
    user: User,
    t: BoundTranslator,
) -> None:
    """Botni ishga tushirish. Til tanlanmagan bo'lsa avval shuni so'raydi."""
    await _claim_referral(container, user, command.args)

    if user.language is None:
        languages = await container.translator.available()
        if len(languages) > 1:
            names = {code: CATALOG[code]["lang.name"] for code in languages}
            await message.answer(
                t("start.choose_language"), reply_markup=language_keyboard(languages, names)
            )
            return

    platforms = await _platform_labels(container, t)
    demo = bool((await container.settings.get_str("ui.demo_url")).strip())
    await message.answer(
        t(
            "start.greeting",
            name=user.full_name or "",
            platforms=platforms,
            status=await _status_line(container, user, t),
        ),
        parse_mode="HTML",
        reply_markup=start_keyboard(t, demo=demo),
    )


async def _claim_referral(container: Container, user: User, payload: str | None) -> None:
    """`/start ref_<id>` payloadidan taklifni yozadi.

    Yozuv faqat bir marta va faqat o'zini o'zi taklif qilmaganda amalga
    oshadi — tekshiruv `UserService` ichida, chunki poyga holatini faqat
    bazaning o'zi to'g'ri hal qila oladi.
    """
    match = _REFERRAL.match((payload or "").strip())
    if match is None:
        return
    if await container.users.record_referral(
        invited_tg_id=user.tg_id, inviter_tg_id=int(match.group(1))
    ):
        logger.info("Taklif yozildi: {} → {}", match.group(1), user.tg_id)


async def handle_invite(
    message: Message, container: Container, user: User, t: BoundTranslator
) -> None:
    """Foydalanuvchining taklif havolasi va uning natijasi."""
    bonus = await container.settings.get_int("limits.referral_bonus_downloads")
    invited = await container.users.referral_count(user.id)
    link = f"https://t.me/{container.bootstrap.BOT_USERNAME}?start=ref_{user.tg_id}"
    await message.answer(
        t("invite.text", link=link, invited=invited, bonus=bonus, earned=invited * bonus),
        parse_mode="HTML",
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        reply_markup=invite_keyboard(link, t),
    )


async def handle_invite_button(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """`/start` ekranidagi tugmadan taklif havolasini ochadi."""
    if isinstance(callback.message, Message):
        await handle_invite(callback.message, container, user, t)
    await callback.answer()


async def handle_help(message: Message, container: Container, t: BoundTranslator) -> None:
    """Yordam matni."""
    platforms = await _platform_labels(container)
    await message.answer(t("help.text", platforms=platforms), parse_mode="HTML")


async def handle_language_choice(callback: CallbackQuery, container: Container, user: User) -> None:
    """Til tanlanganda uni saqlaydi va salomlashadi."""
    code = (callback.data or "").split(":", 1)[1]
    available = await container.translator.available()
    if code not in available:
        await callback.answer()
        return

    await container.users.set_language(user.tg_id, code)
    t = await container.translator.for_user(user_language=code)

    platforms = await _platform_labels(container, t)
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t(
                "start.greeting",
                name=user.full_name or "",
                platforms=platforms,
                status=await _status_line(container, user, t),
            ),
            parse_mode="HTML",
        )
    await callback.answer(t("settings.saved"))


async def track_block(update: ChatMemberUpdated, container: Container) -> None:
    """Foydalanuvchi botni bloklaganini yoki qayta ochganini yozadi.

    Faqat shaxsiy chat: kanal va guruhdagi holat o'zgarishi homiy oqimiga
    tegishli va boshqa joyda ishlanadi.
    """
    if update.chat.type != "private":
        return
    blocked = update.new_chat_member.status == "kicked"
    if await container.users.set_blocked(update.chat.id, blocked=blocked):
        logger.info("Bot {}: {}", "bloklandi" if blocked else "qayta ochildi", update.chat.id)


def build_router() -> Router:
    """`common` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="common")
    router.my_chat_member.register(track_block, F.chat.type == "private")
    # `deep_link=True` YO'Q: u faqat payload bo'lganda mos keladi va
    # oddiy `/start` javobsiz qolardi. Payload `command.args` da keladi.
    router.message.register(handle_start, CommandStart())
    router.message.register(handle_invite, Command("taklif", "invite"))
    router.callback_query.register(handle_invite_button, F.data == "invite:open")
    router.message.register(handle_help, Command("help"))
    router.callback_query.register(handle_language_choice, F.data.startswith("lang:"))
    return router


async def _status_line(container: Container, user: User, t: BoundTranslator) -> str:
    """Foydalanuvchining joriy holati: limit, PRO muddati, taklif bonusi.

    Raqobatchilardan olingan: `/start` qaytib kelgan odam uchun foydali
    bo'lishi kerak, quruq salomlashuv emas. Bu ma'lumot bazada allaqachon
    bor edi va hech qayerda ko'rsatilmasdi.
    """
    subscription = await container.users.active_subscription(user.id)
    if subscription is not None:
        # SQLite vaqt mintaqasini saqlamaydi — `grant_pro` dagi bilan bir xil
        # himoya, aks holda naive va aware sanani ayirishga urinamiz.
        expires = subscription.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return t("start.status_pro", days=max((expires - datetime.now(UTC)).days, 0))

    status = await container.limits.status(user.id, is_pro=False)
    if status.daily_limit <= 0:
        line = t("start.status_free_unlimited")
    else:
        line = t(
            "start.status_free",
            used=min(status.daily_used, status.daily_limit),
            limit=status.daily_limit,
        )

    invited = await container.users.referral_count(user.id)
    if invited:
        bonus = await container.settings.get_int("limits.referral_bonus_downloads")
        cap = await container.settings.get_int("limits.referral_bonus_cap")
        line += t("start.status_bonus", bonus=min(invited * bonus, cap))
    return line


async def _platform_labels(container: Container, t: BoundTranslator | None = None) -> str:
    """Yoqilgan platformalar ro'yxati.

    `t` berilsa har biriga bitta aniqlik qo'shiladi: quruq nom nima
    olishini aytmaydi, "karusel to'liq" esa aytadi. Tafsilot topilmasa
    nomning o'zi qoladi.
    """
    enabled = [str(code) for code in await container.settings.get_list("platforms.enabled")]
    if t is None:
        return ", ".join(PLATFORM_LABELS.get(code, code) for code in enabled)

    lines = []
    for code in enabled:
        name = PLATFORM_LABELS.get(code, code)
        detail = t(f"platform.{code}")
        lines.append(f"• <b>{name}</b> — {detail}" if detail != f"platform.{code}" else f"• {name}")
    return "\n".join(lines)
