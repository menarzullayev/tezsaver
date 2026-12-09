"""Asosiy buyruqlar: /start, /help va til tanlash."""

from __future__ import annotations

import html
import re

import structlog
from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, ChatMemberUpdated, LinkPreviewOptions, Message

from app.infrastructure.container import Container
from app.modules.download.infrastructure import url_parser
from app.modules.settings.presentation.platforms import platform_labels
from app.modules.users.infrastructure.model import User
from app.modules.users.presentation.start_screen import start_greeting_kwargs
from app.shared.i18n.catalog import CATALOG
from app.shared.i18n.translator import BoundTranslator
from app.shared.presentation.keyboards import (
    help_keyboard,
    invite_keyboard,
    language_keyboard,
    start_keyboard,
)

logger = structlog.get_logger(__name__)

#: `/start ref_123456` — taklif havolasi.
_REFERRAL = re.compile(r"^ref_(\d{5,15})$")
#: `/start utm_instagram` — manba attribution.
_UTM = re.compile(r"^utm_(\w{2,32})$")


#: So'rovda ko'rsatiladigan tillar soni. Har biri alohida qatorda, ya'ni
#: bu to'g'ridan-to'g'ri ekran balandligi. Yuz til qo'shilganda hammasini
#: yozish o'qib bo'lmas devor beradi, shuning uchun chegara bor: klient
#: tili birinchi turgani uchun kesilib qolgani eng ehtimoldan yiroq til.
PROMPT_LANGUAGES = 4


def _order_languages(languages: list[str], client_language: str | None) -> list[str]:
    """Telegram ilovasining tilini birinchi o'ringa qo'yadi.

    Bu tanlov emas, TARTIB. Ilova tili o'quvchining afzalligini bildirmaydi
    — o'zbek odam ingliz tilidagi Telegram'dan foydalanishi mumkin — shuning
    uchun u standart qilib olinmaydi (`ui.follow_client_language` o'chiq
    qoladi, sababi `translator.py` da yozilgan). Lekin ehtimoli eng yuqori
    javobni birinchi qo'yish uchun yetarli signal: noto'g'ri bo'lsa
    foydalanuvchi yonidagi tugmani bosadi, xolos.
    """
    ordered = sorted(languages, key=_language_sort_key)
    if not client_language:
        return ordered

    base = client_language.split("-", 1)[0].lower()
    if base not in ordered:
        return ordered

    return [base, *(code for code in ordered if code != base)]


def _language_sort_key(code: str) -> str:
    """Alifbo tartibi uchun kalit — bayroqsiz, o'z tilidagi nom.

    `lang.name` bayroq bilan boshlanadi (`🇺🇿 O'zbekcha`). Xom satr bo'yicha
    saralash mamlakat kodi bo'yicha saralash bilan bir xil bo'lib qoladi —
    ya'ni odam ko'rayotgan narsa bilan hech qanday aloqasi yo'q tartib.
    """
    name = CATALOG.get(code, {}).get("lang.name", code)
    return name.lstrip("".join(chr(c) for c in range(0x1F1E6, 0x1F200))).strip().casefold()


def _language_prompt(languages: list[str]) -> str:
    """Til so'rovini har bir tilda, alohida qatorda yozadi.

    Bu ekranni ko'rayotgan odamning tili hali noma'lum — aynan shuning
    uchun so'ralyapti. Bitta tilda yozilsa, boshqa tilda o'qiydigan odam
    tushunmaydigan gapni ko'radi, garchi tarjima katalogda tursa ham:
    `resolve()` til tanlanmaguncha `ui.default_language` ga tushadi.

    Iboralar `·` bilan bitta qatorga ulanmaydi: to'rttadan boshlab qator
    o'ralib ketadi va qaysi ibora qayerda tugashi bilinmaydi. Alohida
    qator klaviatura tartibi bilan ham mos tushadi.

    Ro'yxat `ui.available_languages` dan keladi, ya'ni admin tilni
    o'chirsa matn ham qisqaradi — bu yerda qattiq yozilmagan.
    """
    shown = languages[:PROMPT_LANGUAGES]
    lines = [CATALOG[code]["start.choose_language"] for code in shown]
    return "🌐 " + "\n".join(lines)


async def handle_start(
    message: Message,
    command: CommandObject,
    container: Container,
    user: User,
    t: BoundTranslator,
    is_pro: bool,
    is_admin: bool,
) -> None:
    """Botni ishga tushirish. Til tanlanmagan bo'lsa avval shuni so'raydi."""
    await _claim_referral(container, user, command.args)
    await _claim_utm(container, user, command.args)

    handle = url_parser.instagram_deeplink(command.args)
    if handle is not None:
        # Til so'rovi va salomni yutib yubormaslik: odam avatar uchun kelgan.
        from app.modules.download.presentation.handlers import _process_link

        await _process_link(
            message,
            f"https://www.instagram.com/{handle}/",
            container=container,
            user=user,
            is_pro=is_pro,
            is_admin=is_admin,
            t=t,
        )
        return

    if user.language is None:
        languages = await container.translator.available()
        if len(languages) > 1:
            client = message.from_user.language_code if message.from_user else None
            languages = _order_languages(languages, client)
            names = {code: CATALOG[code]["lang.name"] for code in languages}
            await message.answer(
                _language_prompt(languages), reply_markup=language_keyboard(languages, names, t)
            )
            return

    demo = bool((await container.settings.get_str("ui.demo_url")).strip())
    await message.answer(
        t(
            "start.greeting",
            **await start_greeting_kwargs(container, user, t, is_pro=is_pro, is_admin=is_admin),
        ),
        parse_mode="HTML",
        reply_markup=start_keyboard(t, demo=demo, bot_username=container.bootstrap.BOT_USERNAME),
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
        logger.info("referral_recorded", referrer=match.group(1), user_id=user.tg_id)


async def _claim_utm(container: Container, user: User, payload: str | None) -> None:
    """`/start utm_<source>` payloadidan UTM manbasini yozadi."""
    match = _UTM.match((payload or "").strip())
    if match is None:
        return
    await container.broadcast.campaigns.set_utm_on_start(user.tg_id, match.group(1))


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


async def _help_text(container: Container, t: BoundTranslator) -> str:
    """Yordam matni — buyruq va tugma uchun bitta manba.

    Ilgari ikki nusxa edi va huquqiy havolalar faqat buyruq yo'liga
    qo'shilardi: tugma orqali kelgan odam maxfiylik siyosatini umuman
    ko'rmasdi.

    Ikonkali ro'yxat so'raladi, ya'ni xabar `parse_mode="HTML"` bilan
    yuborilishi shart.
    """
    text = t(
        "help.text",
        platforms=await platform_labels(container, icons=True),
        bot=html.escape(container.bootstrap.BOT_USERNAME, quote=True),
    )

    # Sozlanmagan havola qator sifatida ham qo'shilmaydi — ishlamaydigan
    # havolani ko'rsatgandan ko'ra ko'rsatmagan yaxshi. Ikkalasi bir blokda,
    # ketma-ket qator bo'lib turadi.
    legal: list[str] = []
    for key, phrase in (("legal.privacy_url", "help.privacy"), ("legal.terms_url", "help.terms")):
        url = (await container.settings.get_str(key)).strip()
        if url:
            # Ekranlash SHART: qiymat admin panelidan keladi va to'g'ridan-
            # to'g'ri `href="..."` atributiga tushadi. Ichida bitta qo'shtirnoq
            # bo'lsa teg yorilib, Telegram BUTUN xabarni rad etadi — ya'ni
            # `/help` hech kimga ko'rinmay qoladi. `download.py` dagi homiy
            # havolasi allaqachon shunday himoyalangan.
            legal.append(t(phrase, url=html.escape(url, quote=True)))

    return f"{text}\n\n" + "\n".join(legal) if legal else text


async def handle_start_help(
    callback: CallbackQuery, container: Container, t: BoundTranslator
) -> None:
    """`/start` dagi «Qanday ishlatish» tugmasi."""
    if isinstance(callback.message, Message):
        await callback.message.answer(
            await _help_text(container, t), parse_mode="HTML", reply_markup=help_keyboard(t)
        )
    await callback.answer()


async def handle_help(message: Message, container: Container, t: BoundTranslator) -> None:
    """Yordam matni."""
    await message.answer(
        await _help_text(container, t), parse_mode="HTML", reply_markup=help_keyboard(t)
    )


async def handle_language_page(
    callback: CallbackQuery, container: Container, t: BoundTranslator
) -> None:
    """Til ro'yxatining boshqa sahifasi.

    Uchta tilda bu tugma umuman chiqmaydi — u ro'yxat bir sahifaga
    sig'magandagina paydo bo'ladi.
    """
    raw = (callback.data or "").split(":", 1)[-1]
    if not raw.isdigit():
        await callback.answer()
        return

    languages = _order_languages(
        await container.translator.available(),
        callback.from_user.language_code if callback.from_user else None,
    )
    names = {code: CATALOG[code]["lang.name"] for code in languages}
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(
            reply_markup=language_keyboard(languages, names, t, page=int(raw))
        )
    await callback.answer()


async def handle_language_choice(
    callback: CallbackQuery,
    container: Container,
    user: User,
    is_pro: bool,
    is_admin: bool,
) -> None:
    """Til tanlanganda uni saqlaydi va salomlashadi."""
    code = (callback.data or "").split(":", 1)[1]
    available = await container.translator.available()
    if code not in available:
        await callback.answer()
        return

    await container.users.set_language(user.tg_id, code)
    t = await container.translator.for_user(user_language=code)

    demo = bool((await container.settings.get_str("ui.demo_url")).strip())
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t(
                "start.greeting",
                **await start_greeting_kwargs(container, user, t, is_pro=is_pro, is_admin=is_admin),
            ),
            parse_mode="HTML",
            reply_markup=start_keyboard(
                t, demo=demo, bot_username=container.bootstrap.BOT_USERNAME
            ),
        )
    await callback.answer(t("settings.saved"))


async def handle_start_back(
    callback: CallbackQuery,
    container: Container,
    user: User,
    t: BoundTranslator,
    is_pro: bool,
    is_admin: bool,
) -> None:
    """Yordam ekranidan boshiga qaytish.

    Yangi xabar yuborilmaydi — yordam xabarining o'zi salomlashuvga
    aylanadi, ya'ni chatda iz qolmaydi.
    """
    demo = bool((await container.settings.get_str("ui.demo_url")).strip())
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t(
                "start.greeting",
                **await start_greeting_kwargs(container, user, t, is_pro=is_pro, is_admin=is_admin),
            ),
            parse_mode="HTML",
            reply_markup=start_keyboard(
                t, demo=demo, bot_username=container.bootstrap.BOT_USERNAME
            ),
        )
    await callback.answer()


async def track_block(update: ChatMemberUpdated, container: Container) -> None:
    """Foydalanuvchi botni bloklaganini yoki qayta ochganini yozadi.

    Faqat shaxsiy chat: kanal va guruhdagi holat o'zgarishi homiy oqimiga
    tegishli va boshqa joyda ishlanadi.
    """
    if update.chat.type != "private":
        return
    blocked = update.new_chat_member.status == "kicked"
    if await container.users.set_blocked(update.chat.id, blocked=blocked):
        logger.info(
            "bot_block_state_changed",
            state="bloklandi" if blocked else "qayta ochildi",
            chat_id=update.chat.id,
        )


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
    router.callback_query.register(handle_start_help, F.data == "start:help")
    router.callback_query.register(handle_start_back, F.data == "start:back")
    router.callback_query.register(handle_language_page, F.data.startswith("lang_page:"))
    router.callback_query.register(handle_language_choice, F.data.startswith("lang:"))
    return router
