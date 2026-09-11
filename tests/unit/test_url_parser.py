"""Havola tahlilchisi: platforma va media identifikatorini aniqlash."""

from __future__ import annotations

import pytest

from app.core.errors import UnsupportedUrlError
from app.services.url_parser import find_urls, instagram_profile, parse, strip_tracking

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


class TestStartTimestamp:
    """`?t=` bor havola videoni o'sha soniyadan ochadi.

    YouTube "ulashish" tugmasi vaqtni o'zi qo'shib beradi, ya'ni bu qiymat
    foydalanuvchi ataylab yozmasa ham keladi. Shuning uchun fayl **kesilmaydi**
    — video to'liq qoladi, faqat o'ynatish nuqtasi ko'chadi.
    """

    @pytest.mark.parametrize(
        ("timestamp", "expected"),
        [
            ("142", 142),
            ("142s", 142),
            ("2m22s", 142),
            ("1h2m3s", 3723),
            ("5m", 300),
            ("1H30M", 5400),
        ],
    )
    def test_reads_every_youtube_form(self, timestamp: str, expected: int) -> None:
        parsed = parse(f"https://youtu.be/dQw4w9WgXcQ?t={timestamp}")
        assert parsed.start_s == expected

    def test_reads_it_from_the_fragment(self) -> None:
        parsed = parse("https://www.youtube.com/watch?v=dQw4w9WgXcQ#t=90")
        assert parsed.start_s == 90

    @pytest.mark.parametrize("timestamp", ["", "abc", "0", "-5", "99999999", "1x2"])
    def test_ignores_what_it_cannot_read(self, timestamp: str) -> None:
        """Tanib bo'lmagan qiymat havolani buzmasligi kerak."""
        parsed = parse(f"https://youtu.be/dQw4w9WgXcQ?t={timestamp}")
        assert parsed.start_s is None
        assert parsed.media_id == "dQw4w9WgXcQ"

    def test_absent_when_the_link_has_none(self) -> None:
        assert parse("https://youtu.be/dQw4w9WgXcQ").start_s is None

    def test_does_not_change_the_cache_key(self) -> None:
        """Bir xil video, turli vaqt belgisi — kesh kaliti bir xil qolishi kerak."""
        plain = parse("https://youtu.be/dQw4w9WgXcQ")
        timed = parse("https://youtu.be/dQw4w9WgXcQ?t=142")
        assert plain.media_id == timed.media_id
        assert plain.canonical_url == timed.canonical_url


class TestInstagramShapes:
    """2026-09-11 RAW: bu shakllarni yt-dlp qabul qiladi, bizning parser rad etardi."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.instagram.com/uniep_rasmiy/reel/Dc--loCslZ0/",
            "https://www.instagram.com/_karimov.571/p/DdC14YdM3_l/",
            "https://m.instagram.com/reel/Dc--loCslZ0/",
        ],
    )
    def test_prefixed_and_mobile_links_are_accepted(self, url: str) -> None:
        result = parse(url)
        assert result.platform == "instagram"
        assert result.media_id in ("Dc--loCslZ0", "DdC14YdM3_l")

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.instagram.com/reels/audio/1234567890123456/",
            "https://www.instagram.com/reel/audio/1234567890123456/",
        ],
    )
    def test_audio_page_is_refused_with_its_own_message(self, url: str) -> None:
        """Ilgari `media_id="audio"` — hamma musiqa sahifasi bitta kesh kaliti edi."""
        from app.core.errors import InstagramAudioPageError

        with pytest.raises(InstagramAudioPageError):
            parse(url)

    def test_highlight_is_not_cacheable(self) -> None:
        """Highlight'ga yangi story qo'shilib boradi — ID bir xil, tarkib boshqa."""
        result = parse("https://www.instagram.com/stories/highlights/18090946048123978/")
        assert result.media_id == "18090946048123978"
        assert result.cacheable is False

    def test_regular_media_stays_cacheable(self) -> None:
        assert parse("https://www.instagram.com/reel/Dc--loCslZ0/").cacheable is True
        assert parse("https://www.instagram.com/stories/someone/3412345678901234567/").cacheable


class TestInstagramProfile:
    """Profil havolasi — HD profil rasmi (2026-09-11, 14-qaror)."""

    def test_a_profile_link_asks_for_the_avatar(self) -> None:
        result = parse("https://www.instagram.com/narzullayevme/")
        assert (result.platform, result.kind, result.cacheable) == ("instagram", "avatar", False)
        assert result.canonical_url == "https://www.instagram.com/narzullayevme/"

    def test_a_dot_in_the_username_survives(self) -> None:
        """`.` ID'da ruxsat etilmagan, Instagram username'ida esa `-` bo'lmaydi."""
        url = "https://www.instagram.com/collabwithcreator.in/?igsh=MWx0"
        result = parse(url)
        assert result.media_id == "collabwithcreator-in"
        assert result.canonical_url == "https://www.instagram.com/collabwithcreator.in/"
        assert instagram_profile(url) == "collabwithcreator.in"

    @pytest.mark.parametrize("page", ["explore", "accounts", "direct", "reels", "stories"])
    def test_instagram_pages_are_not_profiles(self, page: str) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse(f"https://www.instagram.com/{page}/")

    def test_other_links_are_not_profiles(self) -> None:
        assert parse("https://www.instagram.com/reel/Dc--loCslZ0/").kind == "media"
        assert instagram_profile("https://www.instagram.com/reel/Dc--loCslZ0/") is None
        assert instagram_profile("https://www.youtube.com/@mrbeast") is None
        assert instagram_profile("not a link") is None
