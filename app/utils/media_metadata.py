"""YouTube va boshqa manbalardan olingan metadata matnini formatlash."""

from __future__ import annotations

import html
import re


def format_view_count(count: int | None) -> str | None:
    """Ko'rishlar sonini qisqa matnga aylantiradi (masalan 1.8B, 19M)."""
    if count is None or count < 0:
        return None
    if count >= 1_000_000_000:
        text = f"{count / 1_000_000_000:.1f}B"
    elif count >= 1_000_000:
        text = f"{count / 1_000_000:.1f}M"
    elif count >= 1_000:
        text = f"{count / 1_000:.1f}K"
    else:
        return str(count)
    return text.replace(".0B", "B").replace(".0M", "M").replace(".0K", "K")


def format_channel_label(uploader: str | None, uploader_id: str | None) -> str | None:
    """Kanal/muallif qatorini HTML-ekranlangan holda qaytaradi.

    `uploader_id` har doim ham handle emas: VK guruh raqamini beradi
    (`-22822305`), Facebook sahifa raqamini, Instagram esa hisob raqamini.
    Ularga `@` qo'shilsa caption'da `@-22822305` kabi ma'nosiz narsa
    chiqadi — kuzatilgan, uchala platformada ham. Faqat raqamdan iborat
    qiymat handle emas, ko'rinadigan nomga tushamiz.
    """
    if uploader_id:
        handle = uploader_id.strip()
        if handle.startswith("@"):
            return html.escape(handle, quote=False)
        numeric = handle.lstrip("-").isdigit()
        if not numeric and not handle.startswith("UC") and len(handle) <= 64:
            return html.escape(f"@{handle}", quote=False)
    if uploader:
        return html.escape(uploader.strip(), quote=False)
    return None


def format_caption_meta(
    *,
    uploader: str | None,
    uploader_id: str | None,
    view_count: int | None,
) -> str | None:
    """Caption ostidagi meta qator: 👁 1.8B · @kanal."""
    parts: list[str] = []
    views = format_view_count(view_count)
    if views:
        parts.append(f"👁 {views}")
    channel = format_channel_label(uploader, uploader_id)
    if channel:
        parts.append(channel)
    if not parts:
        return None
    return " · ".join(parts)


#: Tavsif ichidagi ochiq havola.
_URL_IN_TEXT = re.compile(r"https?://\S+")


def truncate_description(text: str | None, *, max_len: int = 250) -> str | None:
    """Tavsifni picker uchun qisqartiradi, ekranlaydi va havolalarni so'ndiradi.

    Tavsif — manba platformadagi begona odam yozgan matn. HTML ekranlash
    in'yeksiyani to'sadi, lekin ochiq URL'ni Telegram HTML rejimida O'ZI
    bosiladigan havolaga aylantiradi: natijada begona (ehtimol firibgar)
    manzil bizning botimiz nomidan chiqqan xabarda turadi.

    `<code>` ichida manzil ko'rinadi va nusxalanadi, lekin bosilmaydi.

    Chaqiruvchi matnni `parse_mode="HTML"` bilan yuborishi SHART.
    """
    if not text:
        return None
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return None
    if len(clean) > max_len:
        clean = clean[: max_len - 1].rstrip() + "…"
    escaped = html.escape(clean, quote=False)
    return _URL_IN_TEXT.sub(lambda m: f"<code>{m.group(0)}</code>", escaped)
