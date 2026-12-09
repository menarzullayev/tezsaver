"""Inline klaviaturalar.

Barcha tugmalar matni tarjimondan, ro'yxatlar esa sozlamalardan quriladi —
kodda birorta ham qattiq yozilgan matn yoki variant yo'q.
"""

from __future__ import annotations

from math import ceil
from urllib.parse import quote

from aiogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.modules.sponsors.infrastructure.gate_service import GateChannel
from app.shared.i18n.translator import BoundTranslator


def start_keyboard(
    t: BoundTranslator, *, demo: bool, bot_username: str
) -> InlineKeyboardMarkup | None:
    """`/start` ostidagi tugmalar."""
    builder = InlineKeyboardBuilder()
    if demo:
        builder.row(InlineKeyboardButton(text=t("start.demo_button"), callback_data="demo:play"))
    builder.row(InlineKeyboardButton(text=t("gate.pro_button"), callback_data="pro:open"))
    builder.row(
        InlineKeyboardButton(
            text=t("start.group_button"),
            url=f"https://t.me/{bot_username}?startgroup=",
        )
    )
    builder.row(
        InlineKeyboardButton(text=t("start.history_button"), callback_data="hist:open"),
        InlineKeyboardButton(text=t("start.settings_button"), callback_data="set:open"),
    )
    builder.row(
        InlineKeyboardButton(text=t("start.help_button"), callback_data="start:help"),
        InlineKeyboardButton(text=t("start.lang_button"), callback_data="set:language"),
    )
    builder.row(InlineKeyboardButton(text=t("start.invite_button"), callback_data="invite:open"))
    return builder.as_markup()


#: Bir qatordagi til tugmalari. Uchta til bitta qatorga sig'adi — bu
#: `@Gozilla_bot` (201k foydalanuvchi) da o'lchangan ixcham joylashuv.
#: Ro'yxat o'sganda qator kengligi o'zgarmaydi, faqat qator soni ortadi.
LANGUAGE_COLUMNS = 3


def _language_columns(count: int) -> int:
    """Oxirgi qatorda yolg'iz tugma qolmaydigan eng keng joylashuv.

    To'rt til uch ustunga 3+1 bo'lib tushardi va to'rtinchisi yolg'iz
    qolardi. Ikki ustunda esa 2x2 chiqadi. Uch til uchun aksincha: uch
    ustun bitta qator, ikki ustun 2+1. Ya'ni son qat'iy bo'lmasligi kerak.

    Yettita kabi sonlarda ikkala variant ham yolg'iz tugma beradi — u holda
    kengrog'i tanlanadi, chunki sahifa qisqaroq bo'ladi.
    """
    for columns in (LANGUAGE_COLUMNS, 2):
        if count % columns != 1:
            return columns
    return LANGUAGE_COLUMNS


#: Bir sahifadagi tillar. Telegram klaviaturaga 100 tagacha tugma qo'yishga
#: ruxsat beradi, lekin telefonda 12 tadan ortig'i uzun aylantirishga
#: aylanadi. Shu chegaradan oshgani sahifalanadi.
LANGUAGE_PAGE_SIZE = 12


def language_keyboard(
    languages: list[str], names: dict[str, str], t: BoundTranslator, *, page: int = 0
) -> InlineKeyboardMarkup:
    """Til tanlash klaviaturasi, sahifalash bilan.

    Ustun soni tillar soniga moslashadi (`_language_columns`), sahifa
    to'lganda sahifalanadi. Yuz til qo'shilganda ham bu funksiya
    o'zgarmaydi — ya'ni yangi til qo'shish katalogga tarjima qo'shishdan
    iborat bo'lib qoladi, klaviatura kodiga tegilmaydi.
    """
    pages = max(1, ceil(len(languages) / LANGUAGE_PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    start = page * LANGUAGE_PAGE_SIZE
    visible = languages[start : start + LANGUAGE_PAGE_SIZE]

    builder = InlineKeyboardBuilder()
    for code in visible:
        builder.button(text=names.get(code, code), callback_data=f"lang:{code}")
    builder.adjust(_language_columns(len(visible)))

    # Prefiks ataylab `lang:` emas: `handle_language_choice` `lang:` bilan
    # boshlanadigan hamma narsani til kodi deb o'qiydi.
    if pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 0:
            nav.append(
                InlineKeyboardButton(text=t("language.prev"), callback_data=f"lang_page:{page - 1}")
            )
        if page < pages - 1:
            nav.append(
                InlineKeyboardButton(text=t("language.next"), callback_data=f"lang_page:{page + 1}")
            )
        builder.row(*nav)

    return builder.as_markup()


def help_keyboard(t: BoundTranslator) -> InlineKeyboardMarkup:
    """`/help` ostidagi yagona tugma — boshiga qaytish.

    Ilgari bu ekrandan chiqish uchun `/start` ni QO'LDA yozish kerak edi.
    Tugma yordam xabarini salomlashuvga aylantiradi, ya'ni chatda ortiqcha
    xabar qolmaydi.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=t("common.back"), callback_data="start:back")
    return builder.as_markup()


def back_to_settings_keyboard(t: BoundTranslator) -> InlineKeyboardMarkup:
    """Saqlangandan keyin sozlamalarga qaytaradigan yagona tugma.

    Ilgari sifat yoki til saqlangach ekranda bitta ham tugma qolmasdi va
    qaytish uchun `/sozlamalar` ni qayta yozish kerak edi.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text=t("common.back"), callback_data="set:open")
    return builder.as_markup()


def gate_keyboard(
    channels: tuple[GateChannel, ...],
    t: BoundTranslator,
    *,
    pending_token: str,
    paid_stars: int = 0,
) -> InlineKeyboardMarkup:
    """Homiy kanallar va tasdiqlash tugmasi.

    `pending_token` kutilayotgan so'rovni saqlaydi — obunadan keyin
    foydalanuvchi havolani qayta yubormasligi kerak (ADR-002 talabi).
    """
    builder = InlineKeyboardBuilder()
    for channel in channels:
        builder.row(
            InlineKeyboardButton(
                text=t("gate.subscribe_button", title=channel.title),
                url=channel.invite_link,
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=t("gate.check_button"), callback_data=f"gate:check:{pending_token}"
        )
    )
    if paid_stars > 0:
        builder.row(
            InlineKeyboardButton(
                text=t("paid.gate_button", stars=paid_stars),
                callback_data=f"pay:{pending_token}:",
            )
        )
    builder.row(InlineKeyboardButton(text=t("gate.pro_button"), callback_data="pro:open"))
    return builder.as_markup()


def quality_keyboard(
    qualities: list[str],
    t: BoundTranslator,
    *,
    token: str,
    sizes: dict[str, str] | None = None,
    paid: frozenset[str] = frozenset(),
    stars: int = 0,
) -> InlineKeyboardMarkup:
    """Sifat tanlash klaviaturasi.

    Hajm ma'lum bo'lsa tugmada ko'rsatiladi — raqobatchilar tahlilida bu eng
    yaxshi UX deb topilgan (`@Gozilla_bot`, `@SaveYoutubeBot`).
    """
    builder = InlineKeyboardBuilder()
    for quality in qualities:
        size = (sizes or {}).get(quality)
        text = (
            t("download.quality_button", quality=quality, size=size)
            if size
            else t("download.quality_button_unknown", quality=quality)
        )
        if quality in paid:
            # Pullik sifat narxi bilan belgilanadi va boshqa handler'ga boradi:
            # tugma bosilganda yuklash emas, sotuv taklifi ochiladi.
            text = t("paid.quality_button", quality=quality, stars=stars)
            builder.button(text=text, callback_data=f"pay:{token}:{quality}")
        else:
            builder.button(text=text, callback_data=f"dl:{token}:{quality}")
    builder.adjust(2)
    return builder.as_markup()


def settings_keyboard(t: BoundTranslator, *, quality: str, language: str) -> InlineKeyboardMarkup:
    """Foydalanuvchi sozlamalari menyusi."""
    builder = InlineKeyboardBuilder()
    builder.button(text=t("settings.quality", quality=quality), callback_data="set:quality")
    builder.button(text=t("settings.language", language=language), callback_data="set:language")
    builder.adjust(1)
    return builder.as_markup()


def quality_choice_keyboard(qualities: list[str], t: BoundTranslator) -> InlineKeyboardMarkup:
    """Standart sifatni tanlash.

    Oxirgi tugma tanlovni bekor qiladi. Usiz sozlama bir tomonlama eshik
    edi: standart sifat bir marta tanlangach, "har safar so'rash" holatiga
    qaytishning **hech qanday yo'li yo'q** edi.
    """
    builder = InlineKeyboardBuilder()
    for quality in qualities:
        builder.button(text=quality, callback_data=f"setq:{quality}")
    builder.adjust(3)
    builder.row(InlineKeyboardButton(text=t("settings.quality_ask"), callback_data="setq:"))
    return builder.as_markup()


def invite_keyboard(link: str, t: BoundTranslator) -> InlineKeyboardMarkup:
    """Taklif havolasini bir tegishda nusxalash va ulashish tugmalari.

    `copy_text` mijozning o'zida ishlaydi — botga hech narsa kelmaydi, ya'ni
    matnni belgilab, ushlab turib nusxalash kerak emas.
    """
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=t("invite.copy"), copy_text=CopyTextButton(text=link)))
    builder.row(
        InlineKeyboardButton(
            text=t("invite.share"), url=f"https://t.me/share/url?url={quote(link)}"
        )
    )
    return builder.as_markup()


def pro_keyboard(
    t: BoundTranslator, *, methods: list[str], page_url: str, subscription: bool = False
) -> InlineKeyboardMarkup:
    """PRO sotib olish tugmalari.

    Telegram siyosati bo'yicha bot ichida faqat Stars ishlatiladi; qolgan
    usullar tashqi sahifaga havola orqali beriladi (ADR-003).

    `subscription` — tugma matni takrorlanuvchi to'lovni aytishi kerak:
    "to'lash" deb yozib har oylik majburiyat berish rozilikni buzadi.
    """
    builder = InlineKeyboardBuilder()
    if "stars" in methods:
        label = "pro.subscribe_stars" if subscription else "pro.buy_stars"
        builder.row(InlineKeyboardButton(text=t(label), callback_data="pro:stars"))
    if {"click", "payme"} & set(methods):
        builder.row(InlineKeyboardButton(text=t("pro.buy_other"), url=page_url))
    if "p2p_card" in methods:
        builder.row(InlineKeyboardButton(text=t("pay.method_p2p"), callback_data="pro:p2p"))
    return builder.as_markup()


def history_keyboard(
    entries: list[tuple[int, str]],
    t: BoundTranslator,
    *,
    page: int = 0,
    has_next: bool = False,
) -> InlineKeyboardMarkup:
    """Tarixdan qayta yuklash tugmalari va sahifalash.

    Raqamlar sahifa ichida qayta boshlanadi, shuning uchun tugma matni
    ro'yxatdagi tartib raqamiga mos keladi — foydalanuvchi "3-chi" deb
    ko'rgan narsani "3" tugmasi bilan oladi.
    """
    builder = InlineKeyboardBuilder()
    for index, (download_id, _) in enumerate(entries, start=1):
        builder.button(text=str(index), callback_data=f"re:{download_id}")
    builder.adjust(5)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text=t("history.prev"), callback_data=f"hist:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton(text=t("history.next"), callback_data=f"hist:{page + 1}"))
    if nav:
        builder.row(*nav)
    return builder.as_markup()
