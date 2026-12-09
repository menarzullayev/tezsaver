"""Admin panel — barcha sozlamalarni Telegram orqali boshqarish.

Reyestrdagi **har bir** sozlama shu yerdan ko'riladi va o'zgartiriladi.
Panel qo'lda yozilgan ro'yxatga tayanmaydi: toifalar va maydonlar
`app.modules.settings.domain.registry` dan olinadi, shuning uchun yangi sozlama qo'shilganda
panelga tegish shart emas.
"""

from __future__ import annotations

import html
from datetime import UTC, datetime
from typing import Any

import structlog
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.infrastructure.container import Container
from app.modules.settings.domain.registry import (
    CATEGORIES,
    SettingSpec,
    get_spec,
    specs_by_category,
)
from app.shared.config.logging_setup import configure_logging
from app.shared.core.errors import SettingValidationError
from app.shared.i18n.translator import BoundTranslator

logger = structlog.get_logger(__name__)


class AdminStates(StatesGroup):
    """Sozlama qiymatini kiritish holati."""

    waiting_value = State()


async def open_panel(message: Message, is_admin: bool, t: BoundTranslator) -> None:
    """Admin panelni ochadi."""
    if not is_admin:
        await message.answer(t("admin.denied"))
        return
    await message.answer(t("admin.panel"), parse_mode="HTML", reply_markup=_panel_keyboard(t))


async def back_to_panel(callback: CallbackQuery, is_admin: bool, t: BoundTranslator) -> None:
    """Bosh menyuga qaytish."""
    if not await _guard(callback, is_admin, t):
        return
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("admin.panel"), parse_mode="HTML", reply_markup=_panel_keyboard(t)
        )
    await callback.answer()


async def show_categories(callback: CallbackQuery, is_admin: bool, t: BoundTranslator) -> None:
    """Sozlama toifalari ro'yxati."""
    if not await _guard(callback, is_admin, t):
        return

    builder = InlineKeyboardBuilder()
    for category in CATEGORIES:
        count = len(specs_by_category(category))
        builder.button(text=f"{category} ({count})", callback_data=f"adm:cat:{category}")
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text=t("admin.changed"), callback_data="adm:changed"))
    builder.row(InlineKeyboardButton(text=t("common.back"), callback_data="adm:panel"))

    if isinstance(callback.message, Message):
        await callback.message.edit_text(t("admin.settings"), reply_markup=builder.as_markup())
    await callback.answer()


async def show_changed(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Standartdan farq qiladigan sozlamalar — bitta ekranda.

    85 sozlamadan odatda bir nechtasi o'zgartiriladi. Usiz "biz nimani
    o'zgartirganmiz?" degan savolga javob berish uchun 11 toifani qo'lda
    ochib chiqish kerak edi — reliz oldidan va nosozlik qidirganda
    aynan shu savol beriladi.
    """
    if not await _guard(callback, is_admin, t):
        return

    keys = await container.settings.overridden()
    builder = InlineKeyboardBuilder()
    if keys:
        lines = [t("admin.changed_title", count=len(keys)), ""]
        for key in keys:
            spec = get_spec(key)
            value = await container.settings.get(key)
            shown = t("admin.secret_masked") if spec.secret else _format(value)
            default = t("admin.secret_masked") if spec.secret else _format(spec.copy_default())
            shown_html = html.escape(shown, quote=False)
            default_html = html.escape(default, quote=False)
            lines.append(f"• <code>{key}</code> = <b>{shown_html}</b>  <i>({default_html})</i>")
            builder.row(
                InlineKeyboardButton(text=f"{key} · {_clip(shown)}", callback_data=f"adm:key:{key}")
            )
    else:
        lines = [t("admin.changed_empty")]

    builder.row(InlineKeyboardButton(text=t("common.back"), callback_data="adm:cats"))
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            "\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup()
        )
    await callback.answer()


async def show_category(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Toifadagi sozlamalar va ularning joriy qiymatlari."""
    if not await _guard(callback, is_admin, t):
        return

    category = (callback.data or "").rsplit(":", 1)[-1]
    await _render_category(callback, container, category, t)
    await callback.answer()


async def _render_category(
    callback: CallbackQuery, container: Container, category: str, t: BoundTranslator
) -> None:
    """Toifa ekranini chizadi (ochilganda ham, o'zgartirilgandan keyin ham).

    Qiymat XABARDA emas, TUGMADA ko'rsatiladi: ilgari kalitlar ro'yxati
    tugmalarda, qiymatlari esa xabar matnida edi va ko'z ikki joyni
    solishtirishga majbur bo'lardi. Mantiqiy sozlama esa shu yerning
    o'zida o'giriladi — ilgari uni teskarisiga qilish uchun to'rt bosish
    kerak edi (toifa → kalit → Ha/Yo'q → orqaga).
    """
    specs = specs_by_category(category)

    builder = InlineKeyboardBuilder()
    for spec in specs:
        value = await container.settings.get(spec.key)
        shown = t("admin.secret_masked") if spec.secret else _format(value)
        short = spec.key.split(".", 1)[-1]
        if spec.type == "bool" and not spec.secret:
            builder.row(
                InlineKeyboardButton(text=f"{shown} {short}", callback_data=f"adm:flip:{spec.key}"),
                InlineKeyboardButton(text="⚙️", callback_data=f"adm:key:{spec.key}"),
            )
        else:
            builder.row(
                InlineKeyboardButton(
                    text=f"{short} · {_clip(shown)}", callback_data=f"adm:key:{spec.key}"
                )
            )

    builder.row(InlineKeyboardButton(text=t("common.back"), callback_data="adm:cats"))

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("admin.category_title", category=category, count=len(specs)),
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )


async def flip_bool(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Mantiqiy sozlamani ro'yxatdan chiqmasdan teskarisiga o'giradi."""
    if not await _guard(callback, is_admin, t):
        return

    key = (callback.data or "").split(":", 2)[-1]
    spec = get_spec(key)
    current = await container.settings.get(key)
    try:
        value = await container.settings.set(key, not current, updated_by=callback.from_user.id)
    except SettingValidationError as exc:
        await callback.answer(t("error.setting_invalid", detail=exc.detail), show_alert=True)
        return

    _apply_log_level(container, key, value)
    await callback.answer(f"{key} = {_format(value)}")
    await _render_category(callback, container, spec.category, t)


async def show_setting(
    callback: CallbackQuery,
    container: Container,
    state: FSMContext,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Bitta sozlama: tavsif, joriy qiymat va o'zgartirish taklifi."""
    if not await _guard(callback, is_admin, t):
        return

    key = (callback.data or "").split(":", 2)[-1]
    await _render_setting(callback, container, key, t)
    await state.clear()
    await callback.answer()


async def step_value(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Butun sonni tugma bilan oshiradi/kamaytiradi — klaviatura ochilmaydi.

    Chegaraga urilgan qadam bazaga YOZILMAYDI: aks holda har bosish
    o'zgarishsiz yozuv qoldirar va sozlama "o'zgartirilgan" ro'yxatiga
    bekordan tushardi.
    """
    if not await _guard(callback, is_admin, t):
        return

    _, _, key, raw = (callback.data or "").split(":", 3)
    spec = get_spec(key)
    current = int(await container.settings.get(key))
    target = current + int(raw)
    if spec.minimum is not None:
        target = max(target, int(spec.minimum))
    if spec.maximum is not None:
        target = min(target, int(spec.maximum))
    if target == current:
        await callback.answer(t("admin.step_at_limit", value=current))
        return

    try:
        value = await container.settings.set(key, target, updated_by=callback.from_user.id)
    except SettingValidationError as exc:
        await callback.answer(t("error.setting_invalid", detail=exc.detail), show_alert=True)
        return

    _apply_log_level(container, key, value)
    await callback.answer(f"{key} = {_format(value)}")
    await _render_setting(callback, container, key, t)


async def _render_setting(
    callback: CallbackQuery, container: Container, key: str, t: BoundTranslator
) -> None:
    """Bitta sozlama ekranini chizadi (ochilganda ham, qadamdan keyin ham)."""
    spec = get_spec(key)
    info = await container.settings.describe(key)
    shown = t("admin.secret_masked") if spec.secret else _format(info["value"])

    description = [spec.description, "", f"Tur: <code>{spec.type}</code>"]
    if spec.minimum is not None or spec.maximum is not None:
        description.append(f"Oraliq: {spec.minimum} … {spec.maximum}")
    if spec.choices:
        description.append("Variantlar: " + ", ".join(map(str, spec.choices)))
    if not spec.secret:
        description.append(f"Standart: <code>{_format(spec.copy_default())}</code>")

    builder = InlineKeyboardBuilder()
    if spec.choices and spec.type in ("str",):
        for choice in spec.choices:
            builder.button(text=str(choice), callback_data=f"adm:set:{key}:{choice}")
        builder.adjust(3)
    elif spec.type == "bool":
        builder.button(text=t("common.yes"), callback_data=f"adm:set:{key}:true")
        builder.button(text=t("common.no"), callback_data=f"adm:set:{key}:false")
        builder.adjust(2)

    if steps := _steps(spec):
        # `- ... +` qatori: 42 ta butun sonli sozlamaning ko'pida qiymat bir
        # necha birlikka suriladi, ya'ni raqamni qo'lda terish ortiqcha.
        # Qadam oraliqqa qarab tanlanadi: 1…10 uchun bittalab, 0…10000
        # uchun yuztalab — aks holda tugma foydasiz bo'lardi.
        row = [
            InlineKeyboardButton(text=f"-{step}", callback_data=f"adm:step:{key}:-{step}")
            for step in reversed(steps)
        ]
        row.append(InlineKeyboardButton(text=shown, callback_data=f"adm:key:{key}"))
        row += [
            InlineKeyboardButton(text=f"+{step}", callback_data=f"adm:step:{key}:{step}")
            for step in steps
        ]
        builder.row(*row)

    builder.row(InlineKeyboardButton(text=t("admin.setting_edit"), callback_data=f"adm:edit:{key}"))
    builder.row(
        InlineKeyboardButton(text=t("admin.setting_reset_button"), callback_data=f"adm:reset:{key}")
    )
    builder.row(
        InlineKeyboardButton(text=t("common.back"), callback_data=f"adm:cat:{spec.category}")
    )

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t(
                "admin.setting_prompt",
                key=key,
                description="\n".join(description),
                value=html.escape(shown, quote=False),
            ),
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )


async def set_from_button(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Tugma orqali qiymat o'rnatish (mantiqiy va tanlovli sozlamalar)."""
    if not await _guard(callback, is_admin, t):
        return

    _, _, key, raw = (callback.data or "").split(":", 3)
    try:
        value = await container.settings.set(key, raw, updated_by=callback.from_user.id)
        _apply_log_level(container, key, value)
    except SettingValidationError as exc:
        await callback.answer(t("error.setting_invalid", detail=exc.detail), show_alert=True)
        return

    await callback.answer(t("settings.saved"))
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("admin.setting_updated", key=key, value=html.escape(_format(value), quote=False)),
            parse_mode="HTML",
            reply_markup=_after_change_keyboard(key, t),
        )


async def ask_value(
    callback: CallbackQuery, state: FSMContext, is_admin: bool, t: BoundTranslator
) -> None:
    """Qiymatni matn sifatida kiritishni so'raydi."""
    if not await _guard(callback, is_admin, t):
        return

    key = (callback.data or "").split(":", 2)[-1]
    spec = get_spec(key)
    await state.set_state(AdminStates.waiting_value)
    await state.update_data(key=key)

    hint = [f"<b>{key}</b>", spec.description, "", f"Tur: <code>{spec.type}</code>"]
    if spec.choices:
        hint.append("Variantlar: " + ", ".join(map(str, spec.choices)))
    if spec.type in ("list_str", "list_int"):
        hint.append("Vergul bilan ajrating: <code>a,b,c</code>")

    # Bekor qilish tugmasi SHART. Holat Redis'da saqlanadi va qayta ishga
    # tushirishdan omon qoladi: tugmasiz ekranda admin qiymat kiritmasa,
    # keyingi HAR QANDAY xabari — jumladan oddiy yuklash havolasi ham —
    # sozlama qiymati deb qabul qilinardi. 2026-09-10 da jonli sinovda
    # aynan shu yuz berdi.
    builder = InlineKeyboardBuilder()
    builder.button(text=t("common.cancel"), callback_data=f"adm:key:{key}")

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            "\n".join(hint), parse_mode="HTML", reply_markup=builder.as_markup()
        )
    await callback.answer()


async def receive_value(
    message: Message,
    state: FSMContext,
    container: Container,
    is_admin: bool,
    t: BoundTranslator,
) -> None:
    """Kiritilgan qiymatni saqlaydi."""
    if not is_admin:
        await state.clear()
        await message.answer(t("admin.denied"))
        return

    # Buyruq — bu qiymat emas, chiqish. Usiz `/admin` yoki `/start` ham
    # sozlama qiymati sifatida yeyilardi va admin holatdan chiqolmasdi.
    if (message.text or "").startswith("/"):
        await state.clear()
        await message.answer(t("admin.setting_edit_cancelled"))
        return

    data = await state.get_data()
    key = str(data.get("key", ""))
    if not key:
        await state.clear()
        return

    try:
        value = await container.settings.set(
            key,
            (message.text or "").strip(),
            updated_by=message.from_user.id if message.from_user else None,
        )
    except SettingValidationError as exc:
        await message.answer(t("error.setting_invalid", detail=exc.detail))
        return
    _apply_log_level(container, key, value)

    await state.clear()
    await message.answer(
        t("admin.setting_updated", key=key, value=html.escape(_format(value), quote=False)),
        parse_mode="HTML",
        reply_markup=_after_change_keyboard(key, t),
    )


async def reset_setting(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Sozlamani standart holatga qaytaradi."""
    if not await _guard(callback, is_admin, t):
        return

    key = (callback.data or "").split(":", 2)[-1]
    default = await container.settings.reset(key, updated_by=callback.from_user.id)
    _apply_log_level(container, key, default)
    await callback.answer(t("settings.saved"))
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("admin.setting_reset", key=key),
            parse_mode="HTML",
            reply_markup=_after_change_keyboard(key, t),
        )


async def show_stats(
    callback: CallbackQuery, container: Container, is_admin: bool, t: BoundTranslator
) -> None:
    """Kesh va foydalanish statistikasi."""
    if not await _guard(callback, is_admin, t):
        return

    cache = await container.cache.stats()
    overview, computed_at = await container.overview.collect()
    lines = [
        t("admin.stats"),
        "",
        "👥 <b>Foydalanuvchilar</b>",
        f"Jami: <b>{overview.users_total}</b> · "
        f"Faol ({overview.active_window_days} kun): <b>{overview.users_active}</b>",
        "",
        "📥 <b>Yuklashlar</b>",
        f"Bugun: <b>{overview.downloads_today}</b> · "
        f"Hafta: <b>{overview.downloads_week}</b> · "
        f"Jami: <b>{overview.downloads_total}</b>",
        f"Kuniga o'rtacha: <b>{overview.downloads_per_day:.1f}</b>",
        f"Muvaffaqiyat: <b>{overview.success_rate:.0%}</b> · "
        f"xato: <b>{overview.downloads_failed}</b> · "
        f"yetkazilmadi: <b>{overview.downloads_undelivered}</b>"
        f"{_top_errors(overview.top_errors)}",
        "",
        "💰 <b>Daromad</b>",
        f"Stars balansi: <b>{await _star_balance(callback)}</b>",
        f"Stars to'lovlari: <b>{overview.stars_earned}</b> ⭐",
        f"Homiy slotlari: <b>{overview.sponsor_income:,}</b> UZS".replace(",", " "),
        "",
        "🎯 <b>Homiy gate</b>",
        _conversion_line(*await container.gate.conversion()),
        "",
        "👤 <b>Auditoriya</b>",
        f"Platforma: {_share(overview.platforms) or '—'}",
        f"Til: {_share(overview.languages) or '—'}",
        f"Faol soatlar (UTC): {_hours(overview.peak_hours) or '—'}",
        "",
        f"⚙️ Kesh: <b>{cache.entries}</b> yozuv · hit <b>{cache.hit_rate:.0%}</b>",
        _failure_details(
            await container.downloads.recent_failures(
                limit=await container.settings.get_int("ui.recent_failures")
            )
        ),
        f"🕒 Raqamlar {_snapshot_age(computed_at)}",
    ]
    builder = InlineKeyboardBuilder()
    builder.button(text=t("common.back"), callback_data="adm:panel")

    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            "\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup()
        )
    await callback.answer()


# --------------------------------------------------------------------- ichki


def _share(counts: dict[str, int]) -> str:
    """`{"instagram": 7, "youtube": 3}` → `instagram 70% · youtube 30%`.

    Homiy bilan gaplashganda ulush mutlaq sondan ko'ra ishonarli: "auditoriya
    70% Instagram yuklaydi" — bu sotuv argumenti.
    """
    total = sum(counts.values())
    if not total:
        return ""
    return " · ".join(f"{name} {count / total:.0%}" for name, count in counts.items())


def _hours(counts: dict[int, int]) -> str:
    """Eng faol soatlarni `14:00 · 20:00` ko'rinishida beradi."""
    return " · ".join(f"{hour:02d}:00" for hour in counts)


def _snapshot_age(computed_at: datetime | None) -> str:
    """Raqamlar qachon hisoblanganini aytadi.

    Panel `stats_snapshot` dan o'qiydi — miqyosda jonli hisoblash 100M
    yuklashda ~440 soniya oladi (miqyos.md). Admin raqamlar qanchalik
    yangi ekanini bilishi kerak.
    """
    if computed_at is None:
        return "hozir hisoblandi"
    minutes = int((datetime.now(UTC) - computed_at).total_seconds() // 60)
    if minutes < 60:
        return f"{max(minutes, 0)} daqiqa oldin"
    if minutes < 60 * 24:
        return f"{minutes // 60} soat oldin"
    return f"{minutes // (60 * 24)} kun oldin"


def _apply_log_level(container: Container, key: str, value: object) -> None:
    """Log darajasi o'zgarsa loglashni qayta sozlaydi.

    Bu ataylab `SettingsService` da EMAS, shu yerda: xizmat global jarayon
    holatiga qo'l uzatmasligi kerak. 2026-09-09 da u yerda turganida
    `reset_all()` ni chaqirgan test loglashni ishlab chiqarish fayliga
    yo'naltirib yuborardi va `logger.remove()` tufayli undan keyingi
    testlarning ham sozlamasi almashardi.

    `container.bootstrap` — to'g'ri manba: u shu jarayonga tegishli va
    testda ham o'z tmp yo'liga ishora qiladi.
    """
    if key != "service.log_level":
        return
    bootstrap = container.bootstrap
    configure_logging(str(value), log_format=bootstrap.LOG_FORMAT, diagnose=bootstrap.LOG_DIAGNOSE)
    logger.info("log_level_changed", new_level=value)


def _top_errors(errors: dict[str, int]) -> str:
    """Eng ko'p uchragan xatolarni bitta qatorga yig'adi.

    Kalit prefiksi olib tashlanadi (`error.extract_failed` -> `extract_failed`):
    panelda o'qiladigan qism shu, prefiks har qatorda takrorlanardi.
    """
    if not errors:
        return ""
    parts = ", ".join(f"{key.removeprefix('error.')} {count}" for key, count in errors.items())
    return f" ({parts})"


def _failure_details(rows: list[tuple[str, str]]) -> str:
    """Oxirgi nosozliklarning xom sababi.

    Yig'ma son ("extract_failed 14") nima qilish kerakligini aytmaydi;
    xom matn aytadi — masalan "Sign in to confirm" cookie kerakligini,
    "HTTP Error 429" esa kutish kerakligini bildiradi.
    """
    if not rows:
        return ""
    lines = [
        f"• <code>{html.escape(platform, quote=False)}</code> "
        f"{html.escape(_clip(detail, 90), quote=False)}"
        for platform, detail in rows
    ]
    return "\n🔎 <b>Oxirgi nosozliklar</b>\n" + "\n".join(lines)


def _conversion_line(shown: int, passed: int) -> str:
    """Gate konversiyasi — homiyga aytiladigan yagona o'lchov."""
    if not shown:
        return "Hali ko'rsatilmagan"
    return f"Ko'rsatildi: <b>{shown}</b> · obuna bo'ldi: <b>{passed}</b> ({passed / shown:.0%})"


async def _star_balance(callback: CallbackQuery) -> str:
    """Telegram'dagi Stars balansi.

    Tarmoq so'rovi — u yiqilsa butun panel ochilmay qolmasligi kerak, shuning
    uchun xatolik chizichaga aylanadi.
    """
    try:
        balance = await callback.bot.get_my_star_balance() if callback.bot else None
    except Exception as exc:  # pragma: no cover — Telegram tomonidagi nosozlik
        logger.warning("stars_balance_unavailable", error=str(exc))
        return "—"
    return f"{balance.amount} ⭐" if balance else "—"


def _panel_keyboard(t: BoundTranslator) -> Any:
    """Admin panel bosh menyusi."""
    builder = InlineKeyboardBuilder()
    builder.button(text=t("admin.settings"), callback_data="adm:cats")
    builder.button(text=t("admin.stats"), callback_data="adm:stats")
    builder.button(text=t("admin.payments"), callback_data="adm:payments")
    builder.button(text=t("admin.sponsors"), callback_data="adm:sponsors")
    builder.button(text=t("admin.broadcast"), callback_data="adm:broadcast")
    builder.adjust(1)
    return builder.as_markup()


def _after_change_keyboard(key: str, t: BoundTranslator) -> Any:
    """O'zgartirishdan keyingi navigatsiya."""
    builder = InlineKeyboardBuilder()
    builder.button(text=t("common.back"), callback_data=f"adm:key:{key}")
    return builder.as_markup()


async def _guard(callback: CallbackQuery, is_admin: bool, t: BoundTranslator) -> bool:
    """Ruxsatni tekshiradi."""
    if is_admin:
        return True
    await callback.answer(t("admin.denied"), show_alert=True)
    return False


def _steps(spec: SettingSpec) -> tuple[int, ...]:
    """Butun son uchun tugma qadamlari; oraliq noma'lum bo'lsa — yo'q.

    Qadam oraliq kengligidan olinadi. `pro.price_uzs` (0…10^9) uchun
    stepper ma'nosiz: 20 000 ga yetish uchun yuzlab bosish kerak bo'lardi
    — u ataylab matn kiritishda qoladi.
    """
    if spec.type != "int" or spec.minimum is None or spec.maximum is None:
        return ()
    span = int(spec.maximum) - int(spec.minimum)
    if span <= 20:
        return (1,)
    if span <= 200:
        return (1, 10)
    if span <= 5_000:
        return (10, 100)
    if span <= 100_000:
        return (100, 1_000)
    return ()


def _clip(text: str, limit: int = 22) -> str:
    """Tugma yorlig'i uchun qisqartiradi — to'liq qiymat sozlama ekranida."""
    return text if len(text) <= limit else f"{text[: limit - 1]}…"


def _format(value: Any) -> str:
    """Qiymatni ko'rsatish uchun matnga aylantiradi."""
    if isinstance(value, bool):
        return "✅" if value else "❌"
    if isinstance(value, list):
        return ", ".join(map(str, value)) if value else "—"
    if value == "":
        return "—"
    return str(value)


def build_router() -> Router:
    """`admin` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="admin")
    router.message.register(open_panel, Command("admin"))
    router.callback_query.register(back_to_panel, F.data == "adm:panel")
    router.callback_query.register(show_categories, F.data == "adm:cats")
    router.callback_query.register(show_changed, F.data == "adm:changed")
    router.callback_query.register(show_category, F.data.startswith("adm:cat:"))
    router.callback_query.register(show_setting, F.data.startswith("adm:key:"))
    router.callback_query.register(set_from_button, F.data.startswith("adm:set:"))
    router.callback_query.register(flip_bool, F.data.startswith("adm:flip:"))
    router.callback_query.register(step_value, F.data.startswith("adm:step:"))
    router.callback_query.register(ask_value, F.data.startswith("adm:edit:"))
    router.message.register(receive_value, AdminStates.waiting_value)
    router.callback_query.register(reset_setting, F.data.startswith("adm:reset:"))
    router.callback_query.register(show_stats, F.data == "adm:stats")
    return router
