"""media_metadata formatlash."""

from __future__ import annotations

from app.utils.media_metadata import (
    format_caption_meta,
    format_channel_label,
    format_view_count,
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
