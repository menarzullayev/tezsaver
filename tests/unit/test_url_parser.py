"""Havola tahlilchisi: platforma va media identifikatorini aniqlash."""

from __future__ import annotations

import pytest

from app.core.errors import UnsupportedUrlError
from app.services.url_parser import find_urls, parse, strip_tracking

pytestmark = pytest.mark.unit


class TestYouTube:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/watch?v=dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
            "https://www.youtube.com/live/dQw4w9WgXcQ",
            "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
        ],
    )
    def test_all_forms_yield_same_identity(self, url: str) -> None:
        result = parse(url)
        assert result.platform == "youtube"
        assert result.media_id == "dQw4w9WgXcQ"

    def test_shorts(self) -> None:
        result = parse("https://www.youtube.com/shorts/abc123XYZ_-")
        assert (result.platform, result.media_id) == ("youtube", "abc123XYZ_-")

    def test_canonical_url_is_stable_across_forms(self) -> None:
        a = parse("https://youtu.be/dQw4w9WgXcQ").canonical_url
        b = parse("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42").canonical_url
        assert a == b, "kesh kaliti bir xil bo'lishi kerak"


class TestInstagram:
    @pytest.mark.parametrize("kind", ["reel", "reels", "p", "tv"])
    def test_all_media_kinds(self, kind: str) -> None:
        result = parse(f"https://www.instagram.com/{kind}/DcyToM_IdCv/")
        assert (result.platform, result.media_id) == ("instagram", "DcyToM_IdCv")

    def test_tracking_params_do_not_change_identity(self) -> None:
        plain = parse("https://www.instagram.com/reel/DcyToM_IdCv/")
        tracked = parse(
            "https://www.instagram.com/reel/DcyToM_IdCv/?utm_source=ig_web_copy_link&igsi=NTc4"
        )
        assert plain.media_id == tracked.media_id
        assert plain.canonical_url == tracked.canonical_url

    def test_story(self) -> None:
        result = parse("https://www.instagram.com/stories/someone/3412345678901234567/")
        assert result.platform == "instagram"
        assert result.media_id == "3412345678901234567"


class TestTikTok:
    def test_full_url(self) -> None:
        result = parse("https://www.tiktok.com/@user/video/7311111111111111111")
        assert (result.platform, result.media_id) == ("tiktok", "7311111111111111111")

    @pytest.mark.parametrize("host", ["vt.tiktok.com", "vm.tiktok.com"])
    def test_short_urls(self, host: str) -> None:
        result = parse(f"https://{host}/ZSXWQSdUQ/")
        assert (result.platform, result.media_id) == ("tiktok", "ZSXWQSdUQ")


class TestOtherPlatforms:
    @pytest.mark.parametrize(
        ("url", "platform", "media_id"),
        [
            ("https://vk.com/video-123_456", "vk", "-123_456"),
            ("https://vkvideo.ru/video1_2", "vk", "1_2"),
            ("https://x.com/user/status/1234567890", "twitter", "1234567890"),
            ("https://twitter.com/user/status/1234567890", "twitter", "1234567890"),
            ("https://www.facebook.com/reel/123456", "facebook", "123456"),
            ("https://fb.watch/aBcDeF/", "facebook", "aBcDeF"),
            ("https://www.pinterest.com/pin/1234567/", "pinterest", "1234567"),
            ("https://pin.it/aBcDeFg", "pinterest", "aBcDeFg"),
        ],
    )
    def test_recognised(self, url: str, platform: str, media_id: str) -> None:
        result = parse(url)
        assert (result.platform, result.media_id) == (platform, media_id)


class TestNormalisation:
    def test_missing_scheme_is_added(self) -> None:
        assert parse("youtu.be/dQw4w9WgXcQ").platform == "youtube"

    def test_surrounding_whitespace_ignored(self) -> None:
        assert parse("  https://youtu.be/dQw4w9WgXcQ  ").media_id == "dQw4w9WgXcQ"

    def test_host_case_is_ignored(self) -> None:
        assert parse("https://YouTu.BE/dQw4w9WgXcQ").platform == "youtube"

    def test_trailing_slash_ignored(self) -> None:
        assert parse("https://www.instagram.com/reel/AbC/").media_id == "AbC"


class TestRejection:
    @pytest.mark.parametrize(
        "url",
        [
            "",
            "   ",
            "not a url at all",
            "https://example.com/video/123",
            "https://google.com",
            "https://youtube.evil.com/watch?v=abc",
        ],
    )
    def test_unsupported_input_rejected(self, url: str) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse(url)

    @pytest.mark.parametrize("scheme", ["ftp", "file", "javascript", "data"])
    def test_non_http_schemes_rejected(self, scheme: str) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse(f"{scheme}://youtube.com/watch?v=abc")

    def test_known_host_without_media_rejected(self) -> None:
        with pytest.raises(UnsupportedUrlError, match="media aniqlanmadi"):
            parse("https://www.youtube.com/feed/subscriptions")


class TestFindUrls:
    def test_extracts_single_url_from_sentence(self) -> None:
        found = find_urls("Manabu havola https://youtu.be/abc123 — yuklab bering")
        assert found == ["https://youtu.be/abc123"]

    def test_extracts_multiple(self) -> None:
        text = "https://a.com/1 va https://b.com/2"
        assert len(find_urls(text)) == 2

    def test_returns_empty_for_plain_text(self) -> None:
        assert find_urls("shunchaki matn") == []

    def test_handles_empty_input(self) -> None:
        assert find_urls("") == []


class TestStripTracking:
    def test_removes_known_tracking_params(self) -> None:
        cleaned = strip_tracking("https://x.com/a?b=1&utm_source=z&fbclid=q")
        assert "utm_source" not in cleaned
        assert "fbclid" not in cleaned
        assert "b=1" in cleaned

    def test_leaves_url_without_query_untouched(self) -> None:
        url = "https://x.com/a"
        assert strip_tracking(url) == url
