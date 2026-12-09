"""yt-dlp xato matnlari -> foydalanuvchiga ko'rsatiladigan toifa.

Har matn 2026-09-11 dagi RAW sinovdan yoki yt-dlp manbasidan AYNAN
olingan. Tartib muhim: Instagram'ning ko'p xabarlari oxirida "--cookies"
maslahati turadi va u "kirish kerak" qatoriga tushib qolardi.
"""

from __future__ import annotations

import pytest

from app.modules.download.infrastructure.extractor import _classify, _YtdlpLog
from app.shared.core.errors import (
    AuthRequiredError,
    ExtractorError,
    MediaNotFoundError,
    PlatformRateLimitError,
)

pytestmark = pytest.mark.unit

_COOKIES = (
    " Use --cookies-from-browser or --cookies for the authentication. See "
    " https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        # jonli bazada 4 marta umumiy xatoga tushgan (Dc8q2AIAE9Q)
        (
            "ERROR: [Instagram] Dc8q2AIAE9Q: This content isn't available to everyone: "
            "It can't be seen by certain audiences.",
            AuthRequiredError,
        ),
        # mavjud bo'lmagan post — ilgari "kirish kerak" derdi
        (
            "ERROR: [Instagram] AAAAAAAAAAA: Instagram sent an empty media response. Check if "
            "this post is accessible in your browser without being logged-in. If it is not, "
            "then" + _COOKIES,
            MediaNotFoundError,
        ),
        # anonim limit — kutish yetadi, kirish shart emas
        (
            "ERROR: [Instagram] X: The webpage request was redirected to the login page. You "
            "have exceeded the rate-limit for accessing posts anonymously." + _COOKIES,
            PlatformRateLimitError,
        ),
        ("Please wait a few minutes before you try again.", PlatformRateLimitError),
        # story — haqiqatan kirish kerak
        (
            "ERROR: [instagram:story] 398: You need to log in to access this content." + _COOKIES,
            AuthRequiredError,
        ),
        ("ERROR: [youtube] x: Sign in to confirm you're not a bot." + _COOKIES, AuthRequiredError),
        ("ERROR: [Instagram] x: some brand new failure", ExtractorError),
    ],
)
def test_message_maps_to_the_right_error(message: str, expected: type[ExtractorError]) -> None:
    assert type(_classify(message, "https://x")) is expected


class TestSizeLog:
    """yt-dlp hajm chegarasidan oshgan faylni XATOSIZ tashlaydi — hajm faqat jurnalda."""

    def test_the_real_size_is_captured(self) -> None:
        log = _YtdlpLog()
        log.debug(
            "\r[download] File is larger than max-filesize (70963979 bytes > 52428800 bytes). Aborting."
        )
        assert log.too_big == (70_963_979, 52_428_800)

    def test_other_lines_are_ignored(self) -> None:
        log = _YtdlpLog()
        log.debug("[info] Downloading 1 format(s): 3")
        log.warning("some warning")
        log.error("ERROR: something")
        assert log.too_big is None


class TestCookieLog:
    """Burner sessiyasi o'lganda yt-dlp faqat ogohlantiradi va anonim davom etadi.

    Cookie eskirgani xato matnida yo'q — faqat jurnalda. Ushlanmasa admin
    burner'ni yangilash kerakligini bilmasdi (18-qaror).
    """

    def test_expired_cookies_are_noticed(self) -> None:
        log = _YtdlpLog()
        log.warning("The provided Instagram account cookies are no longer valid")
        assert log.cookies_expired is True

    def test_ordinary_warnings_are_not(self) -> None:
        log = _YtdlpLog()
        log.warning("No CSRF token set by Instagram API")
        assert log.cookies_expired is False

    def test_the_flag_travels_with_the_error(self) -> None:
        error = _classify(
            "ERROR: [Instagram] x: You need to log in to access this content",
            "https://www.instagram.com/stories/a/1/",
            cookies_expired=True,
        )
        assert isinstance(error, AuthRequiredError)
        assert error.context["cookies_expired"] is True
