"""Foydalanuvchi sozlamalari, tarix va PRO."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.infrastructure.container import Container
from app.modules.users.infrastructure.model import User
from app.shared.i18n.catalog import CATALOG
from app.shared.i18n.translator import BoundTranslator
from app.shared.presentation.keyboards import (
    back_to_settings_keyboard,
    history_keyboard,
    language_keyboard,
    pro_keyboard,
    quality_choice_keyboard,
    settings_keyboard,
)


async def open_settings(
    message: Message, container: Container, user: User, t: BoundTranslator
) -> None:
    """Sozlamalar menyusi."""
    # Sifat tanlanmagan bo'lsa reyestr sukutini ko'rsatish noto'g'ri bo'lardi:
    # bu holatda bot har safar picker chiqaradi, ya'ni ekran xatti-harakatga
    # zid ma'lumot berardi.
    quality = user.preferred_quality or t("settings.quality_unset")
    language = CATALOG.get(t.language, {}).get("lang.name", t.language)
    await message.answer(
        t("settings.title"),
        parse_mode="HTML",
        reply_markup=settings_keyboard(t, quality=quality, language=language),
    )


async def open_settings_button(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """`/start` ekranidagi tugmadan sozlamalarni ochadi."""
    if isinstance(callback.message, Message):
        await open_settings(callback.message, container, user, t)
    await callback.answer()


async def show_history_button(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """`/start` ekranidagi tugmadan tarixni ochadi."""
    if isinstance(callback.message, Message):
        await show_history(callback.message, container, user, t)
    await callback.answer()


async def ask_quality(callback: CallbackQuery, container: Container, t: BoundTranslator) -> None:
    """Standart sifatni tanlash."""
    qualities = await container.settings.get_list("downloader.offered_qualities")
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("settings.ask_quality"), reply_markup=quality_choice_keyboard(qualities, t)
        )
    await callback.answer()


async def save_quality(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """Tanlangan sifatni saqlaydi — keyingi safar so'ralmaydi."""
    quality = (callback.data or "").split(":", 1)[1]
    # Bo'sh qiymat — "har safar so'ralsin", ya'ni tanlovni bekor qilish.
    if quality and quality not in await container.settings.get_list("downloader.offered_qualities"):
        await callback.answer()
        return

    await container.users.set_quality(user.tg_id, quality or None)
    await callback.answer(t("settings.saved"))
    if isinstance(callback.message, Message):
        # Tugmasiz ekran o'lik uch: qaytish uchun `/sozlamalar` ni QAYTA
        # yozish kerak edi. Klaviatura sozlamalar ko'rinishiga qaytaradi.
        await callback.message.edit_text(
            t("settings.quality", quality=quality or t("settings.quality_unset")),
            reply_markup=back_to_settings_keyboard(t),
        )


async def ask_language(callback: CallbackQuery, container: Container, t: BoundTranslator) -> None:
    """Tilni almashtirish."""
    languages = await container.translator.available()
    names = {code: CATALOG[code]["lang.name"] for code in languages}
    if isinstance(callback.message, Message):
        await callback.message.edit_text(
            t("start.choose_language"), reply_markup=language_keyboard(languages, names, t)
        )
    await callback.answer()


async def show_history(
    message: Message, container: Container, user: User, t: BoundTranslator, *, page: int = 0
) -> None:
    """Yuklashlar tarixi — raqobatchilarning hech birida yo'q."""
    page_size = await container.settings.get_int("ui.history_page_size")
    result = await container.downloads.history(user.id, offset=page * page_size)
    rows = result.rows
    if not rows:
        await message.answer(t("history.empty"))
        return

    # Sarlavhalar keshda saqlanadi; kesh tozalangan bo'lsa `media_id` qoladi.
    titles = await container.downloads.history_titles(rows)

    lines = [t("history.title"), ""]
    entries: list[tuple[int, str]] = []
    for index, row in enumerate(rows, start=1):
        title = titles.get(row.media_id) or row.media_id
        lines.append(
            t(
                "history.item",
                index=index,
                title=title,
                quality=row.quality,
                date=row.created_at.strftime("%d.%m"),
            )
        )
        entries.append((int(row.id), title))

    shown = page * page_size + len(rows)
    # Jami son sanalmaydi. Ilgari `history_count()` uni `GROUP BY` bilan
    # hisoblardi — 100 000 yuklashli foydalanuvchida 302 ms, va u har
    # sahifada chaqirilardi. Endi `has_more` bitta ortiq qatordan bilinadi:
    # oxirgi sahifada `shown` aynan jami, undan oldin esa noma'lum.
    if result.has_more or page:
        total = "…" if result.has_more else str(shown)
        lines += ["", t("history.page", shown=shown, total=total)]

    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=history_keyboard(entries, t, page=page, has_next=result.has_more),
    )


async def turn_history_page(
    callback: CallbackQuery, container: Container, user: User, t: BoundTranslator
) -> None:
    """`hist:{page}` — tarixning boshqa sahifasi."""
    raw = (callback.data or "").split(":", 1)[1]
    if not isinstance(callback.message, Message) or not raw.isdigit():
        await callback.answer()
        return
    await callback.answer()
    await show_history(callback.message, container, user, t, page=int(raw))


async def _benefits(container: Container, t: BoundTranslator) -> str:
    """PRO nima berishini aniq raqamlar bilan yozadi.

    "Cheksiz" so'zi yolg'iz turganda hech narsa aytmaydi — foydalanuvchi
    hozir kuniga nechta olayotganini bilmaydi, ya'ni taqqoslaydigan narsasi
    yo'q. Raqamlar sozlamadan olinadi: admin limitni o'zgartirsa matn ham
    o'zgaradi va va'da yolg'onga aylanmaydi.
    """
    free_limit = await container.settings.get_int("limits.free_daily_downloads")
    pro_limit = await container.settings.get_int("limits.pro_daily_downloads")
    unlimited = t("pro.unlimited")
    return t(
        "pro.benefits",
        free_limit=free_limit or unlimited,
        pro_limit=pro_limit or unlimited,
        free_jobs=await container.settings.get_int("limits.free_concurrent_jobs"),
        pro_jobs=await container.settings.get_int("limits.pro_concurrent_jobs"),
    )


async def show_pro(
    message: Message, container: Container, user: User, is_pro: bool, t: BoundTranslator
) -> None:
    """PRO obuna haqida ma'lumot va sotib olish."""
    if is_pro:
        subscription = await container.users.active_subscription(user.id)
        expires = subscription.expires_at.strftime("%Y-%m-%d") if subscription else "—"
        await message.answer(t("pro.active", expires=expires), parse_mode="HTML")
        return

    # Narx ham, usullar ham bitta manbadan — sozlanmagan usul bu yerga yetib
    # kelmaydi (PaymentService.quote uni filtrlaydi).
    price = await container.payments.quote()
    page = await container.settings.get_str("payments.external_page_url")

    recurring = price.recurring
    text = "\n\n".join(
        [
            t("pro.title"),
            await _benefits(container, t),
            t(
                "pro.price_monthly" if recurring else "pro.price",
                stars=price.stars,
                uzs=f"{price.uzs:,}".replace(",", " "),
                days=price.days,
            ),
        ]
    )
    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=pro_keyboard(
            t, methods=list(price.methods), page_url=page, subscription=recurring
        ),
    )


async def open_pro_from_gate(
    callback: CallbackQuery, container: Container, user: User, is_pro: bool, t: BoundTranslator
) -> None:
    """Gate ekranidan PRO sahifasiga o'tish."""
    if isinstance(callback.message, Message):
        await show_pro(callback.message, container, user, is_pro, t)
    await callback.answer()


def build_router() -> Router:
    """`user_settings` handler'larini yangi routerga ulaydi.

    Fabrika ishlatiladi, chunki modul darajasidagi `Router` bir marta
    biriktirilgach qayta ishlatib bo'lmaydi — bu testlarni va bir nechta
    bot nusxasini ishga tushirishni imkonsiz qilardi.
    """
    router = Router(name="user_settings")
    router.message.register(open_settings, Command("sozlamalar", "settings"))
    router.callback_query.register(open_settings_button, F.data == "set:open")
    router.callback_query.register(show_history_button, F.data == "hist:open")
    router.callback_query.register(turn_history_page, F.data.regexp(r"^hist:\d+$"))
    router.callback_query.register(ask_quality, F.data == "set:quality")
    router.callback_query.register(save_quality, F.data.startswith("setq:"))
    router.callback_query.register(ask_language, F.data == "set:language")
    router.message.register(show_history, Command("tarix", "history"))
    router.message.register(show_pro, Command("pro"))
    router.callback_query.register(open_pro_from_gate, F.data == "pro:open")
    return router
