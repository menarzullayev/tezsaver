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


#: Collab mualliflari orasidagi belgi — Instagram o'zi shunday ko'rsatadi.
_AUTHOR_JOIN = " \u00d7 "


def format_caption_meta(
    *,
    uploader: str | None,
    uploader_id: str | None,
    view_count: int | None,
    like_count: int | None = None,
    comment_count: int | None = None,
    authors: tuple[str, ...] = (),
) -> str | None:
    """Caption ostidagi meta qator: 👁 1.8B · @kanal.

    Instagram ko'rishlar sonini bermaydi, layk va izohni beradi:
    ❤️ 584 · 💬 64 · @muallif. Collab postda mualliflar hammasi sanaladi —
    `authors` bo'lsa, `uploader` o'rniga o'sha ishlatiladi (Instagram'da
    `uploader_id` raqam, `uploader` esa ko'rinadigan ism, handle emas).

    Nol ko'rsatilmaydi: "💬 0" ma'lumot emas, shovqin.
    """
    parts: list[str] = []
    views = format_view_count(view_count)
    if views:
        parts.append(f"👁 {views}")
    if like_count:
        parts.append(f"❤️ {format_view_count(like_count)}")
    if comment_count:
        parts.append(f"💬 {format_view_count(comment_count)}")
    channel = (
        _AUTHOR_JOIN.join(html.escape(f"@{name}", quote=False) for name in authors)
        if authors
        else format_channel_label(uploader, uploader_id)
    )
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
    return _unlink(html.escape(clean, quote=False))


def quote_text(text: str, *, max_len: int) -> str:
    """Post matnini caption iqtibosi uchun tayyorlaydi.

    `truncate_description` dan farqi — qator ko'chishlari SAQLANADI:
    Instagram matnida ular ma'noli (ro'yxat, bo'lim, she'r). Havolalar
    o'sha sababdan so'ndiriladi.

    `max_len` ko'rinadigan belgilarda, ekranlashdan OLDIN o'lchanadi:
    Telegram `&amp;` ni bitta belgi deb sanaydi.

    Chaqiruvchi matnni `parse_mode="HTML"` bilan yuborishi SHART.
    """
    clean = text.strip()
    if len(clean) > max_len:
        clean = clean[: max(max_len - 1, 0)].rstrip() + "…"
    return _unlink(html.escape(clean, quote=False))


def _unlink(escaped: str) -> str:
    """Ochiq URL'ni `<code>` ga o'raydi: ko'rinadi, nusxalanadi, bosilmaydi."""
    return _URL_IN_TEXT.sub(lambda m: f"<code>{m.group(0)}</code>", escaped)
