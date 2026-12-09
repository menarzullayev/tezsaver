"""media_metadata formatlash."""

from __future__ import annotations

from app.shared.utils.media_metadata import (
    format_caption_meta,
    format_channel_label,
    format_view_count,
    quote_text,
    truncate_description,
)


def test_format_view_count() -> None:
    assert format_view_count(None) is None
    assert format_view_count(500) == "500"
    assert format_view_count(1500) == "1.5K"
    assert format_view_count(1_900_000) == "1.9M"
    assert format_view_count(1_800_000_000) == "1.8B"


def test_format_channel_label() -> None:
    assert format_channel_label(None, "@RickAstley") == "@RickAstley"
    assert format_channel_label("Rick Astley", "RickAstleyYT") == "@RickAstleyYT"
    assert format_channel_label("Rick Astley", "UCuAXFkgsw1L7xaCfnd5JJOw") == "Rick Astley"


def test_format_caption_meta() -> None:
    assert format_caption_meta(uploader=None, uploader_id=None, view_count=None) is None
    text = format_caption_meta(
        uploader="Rick Astley",
        uploader_id="@RickAstleyYT",
        view_count=1_800_000_000,
    )
    assert text == "👁 1.8B · @RickAstleyYT"


def test_a_link_in_the_description_is_not_clickable() -> None:
    """Tavsif — begona odam yozgan matn.

    HTML ekranlash in'yeksiyani to'sadi, lekin ochiq URL'ni Telegram o'zi
    havolaga aylantiradi va begona manzil bot nomidan chiqqan xabarda
    bosiladigan bo'lib qoladi. `<code>` uni matnga aylantiradi.
    """
    out = truncate_description("Chegirma https://evil.example/pay bugun")

    assert out is not None
    assert "<code>https://evil.example/pay</code>" in out
    assert "<a " not in out


def test_a_description_without_links_is_untouched() -> None:
    assert truncate_description("Oddiy tavsif") == "Oddiy tavsif"


def test_truncate_description() -> None:
    assert truncate_description(None) is None
    assert truncate_description("   ") is None
    long = "a" * 300
    out = truncate_description(long, max_len=250)
    assert out is not None
    assert out.endswith("…")
    escaped = truncate_description("<script>")
    assert escaped is not None
    assert "&lt;" in escaped


def test_a_numeric_id_is_not_a_handle() -> None:
    """VK, Facebook va Instagram `uploader_id` da raqam beradi.

    Unga `@` qo'shilsa caption'da `@-22822305` chiqardi — uchala
    platformada ham kuzatilgan. Raqam handle emas, ko'rinadigan nom
    ishlatiladi.
    """
    assert format_channel_label("VK Zvonki", "-22822305") == "VK Zvonki"
    assert format_channel_label("Meta", "100064860875397") == "Meta"
    assert format_channel_label("jawed", "@jawed") == "@jawed"
    assert format_channel_label("Nom", "handle_uz") == "@handle_uz"


def test_instagram_meta_names_likes_comments_and_every_author() -> None:
    """Collab post `Db3A9Woi3Vu` ning 2026-09-11 dagi xom qiymatlari.

    Instagram `view_count` bermaydi; `uploader_id` raqam, `uploader` esa
    ko'rinadigan ism — shuning uchun mualliflar `authors` dan olinadi.
    """
    text = format_caption_meta(
        uploader="Collab With Creators",
        uploader_id="14140909057",
        view_count=None,
        like_count=25,
        comment_count=7,
        authors=("collabwithcreator.in", "apeitnow.official"),
    )
    assert text == "❤️ 25 · 💬 7 · @collabwithcreator.in \u00d7 @apeitnow.official"


def test_zero_counts_are_not_shown() -> None:
    """`DamkG_nscBO`: 8 layk, 0 izoh — "💬 0" ma'lumot emas."""
    text = format_caption_meta(
        uploader="luckymotion",
        uploader_id="76837241586",
        view_count=None,
        like_count=8,
        comment_count=0,
        authors=("luckymotion8",),
    )
    assert text == "❤️ 8 · @luckymotion8"


def test_quote_text_keeps_line_breaks_and_unlinks() -> None:
    """Instagram matnida qator ko'chishi ma'noli — `truncate_description` uni yo'qotardi."""
    out = quote_text("1-qator\n\n2-qator https://evil.example/x", max_len=100)
    assert out == "1-qator\n\n2-qator <code>https://evil.example/x</code>"


def test_quote_text_counts_what_telegram_counts() -> None:
    """`&` Telegram'da bitta belgi — ekranlangan `&amp;` beshta emas."""
    assert quote_text("&" * 10, max_len=10) == "&amp;" * 10
    assert quote_text("&" * 11, max_len=10) == "&amp;" * 9 + "…"
