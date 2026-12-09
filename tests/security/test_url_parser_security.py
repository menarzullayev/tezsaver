"""Havola tahlilchisiga qarshi hujumlar.

Asosiy savol: zararli yoki g'alati havola tahlilchini chalg'itib, boshqa
platforma nomidan ish bajarishga majbur qila oladimi?
"""

from __future__ import annotations

import pytest

from app.modules.download.infrastructure.url_parser import find_urls, parse
from app.shared.core.errors import UnsupportedUrlError

pytestmark = [pytest.mark.security, pytest.mark.unit]


class TestHostSpoofing:
    """Domenni soxtalashtirish urinishlari rad etilishi kerak."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://youtube.com.evil.tld/watch?v=abc",
            "https://evil.com/youtube.com/watch?v=abc",
            "https://notyoutube.com/watch?v=abc",
            "https://instagram.com.attacker.net/reel/abc",
            "https://tiktok.com@evil.com/video/1",
            "https://evil.com#youtube.com/watch?v=abc",
            "https://evil.com?next=https://youtube.com/watch?v=abc",
        ],
    )
    def test_lookalike_hosts_rejected(self, url: str) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse(url)

    def test_userinfo_host_is_not_trusted(self) -> None:
        """`https://youtube.com@evil.com/...` da haqiqiy host — `evil.com`."""
        with pytest.raises(UnsupportedUrlError):
            parse("https://youtube.com@evil.com/watch?v=abc")


class TestInjectionAttempts:
    """Havola orqali buyruq yoki kod yuborish urinishlari."""

    @pytest.mark.parametrize(
        "payload",
        [
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "file:///etc/passwd",
            "https://youtube.com/watch?v=$(rm -rf /)",
            "https://youtube.com/watch?v=`id`",
            "https://youtube.com/watch?v=a;rm -rf /",
            "https://youtube.com/watch?v=a|whoami",
        ],
    )
    def test_dangerous_payloads_are_rejected_or_neutralised(self, payload: str) -> None:
        """Yo rad etiladi, yo media_id ichida qobiq metabelgilari qolmaydi."""
        try:
            result = parse(payload)
        except UnsupportedUrlError:
            return
        assert not set(result.media_id) & set(";|&`$<>()\n\r "), (
            f"media_id da xavfli belgi qoldi: {result.media_id!r}"
        )

    def test_sql_like_payload_does_not_leak_into_identity(self) -> None:
        try:
            result = parse("https://www.youtube.com/watch?v='; DROP TABLE users; --")
        except UnsupportedUrlError:
            return
        assert "DROP" not in result.canonical_url.upper() or " " not in result.media_id


class TestResourceExhaustion:
    """Katta yoki g'alati kiritma tahlilchini osib qo'ymasligi kerak."""

    def test_very_long_url_is_handled_quickly(self) -> None:
        url = "https://www.youtube.com/watch?v=" + "a" * 100_000
        try:
            parse(url)
        except UnsupportedUrlError:
            pass

    def test_many_urls_in_one_message(self) -> None:
        text = " ".join(f"https://youtu.be/vid{i:07d}" for i in range(2_000))
        assert len(find_urls(text)) == 2_000

    def test_deeply_nested_path_does_not_hang(self) -> None:
        url = "https://www.instagram.com/" + "a/" * 5_000
        with pytest.raises(UnsupportedUrlError):
            parse(url)

    def test_pathological_query_string(self) -> None:
        url = "https://www.youtube.com/watch?" + "&".join(f"p{i}=1" for i in range(5_000))
        with pytest.raises(UnsupportedUrlError):
            parse(url)


class TestUnicodeAndEncoding:
    @pytest.mark.parametrize(
        "url",
        [
            "https://youtub\u0435.com/watch?v=abc",  # oxirgi harf kirillcha
            "https://xn--youtube-hxg.com/watch?v=abc",  # punycode ko'rinishi
            "https://\u042e\u0422\u0423\u0411.\u0440\u0444/watch?v=abc",
        ],
    )
    def test_homograph_domains_rejected(self, url: str) -> None:
        """Lotin harflariga o'xshash kirill domenlari qabul qilinmasligi kerak."""
        with pytest.raises(UnsupportedUrlError):
            parse(url)

    def test_null_byte_in_url(self) -> None:
        with pytest.raises((UnsupportedUrlError, ValueError)):
            parse("https://youtube.com/watch?v=abc\x00evil")

    def test_newline_injection(self) -> None:
        with pytest.raises((UnsupportedUrlError, ValueError)):
            parse("https://youtube.com/watch?v=abc\nHost: evil.com")
