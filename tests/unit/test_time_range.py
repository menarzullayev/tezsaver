"""Havola yonidagi vaqt oralig'ini tanish.

Bu parser foydalanuvchi matniga ishlaydi, ya'ni noto'g'ri tanish qimmat:
havoladagi `100-200` yoki sarlavhadagi `2024-2025` oraliq deb o'qilsa,
odam so'ramagan bo'lakni oladi va nima bo'lganini tushunmaydi.
"""

from __future__ import annotations

import pytest

from app.modules.download.infrastructure.time_range import extract

pytestmark = pytest.mark.unit


class TestRecognisedRanges:
    @pytest.mark.parametrize(
        ("text", "start", "end"),
        [
            ("https://youtube.com/watch?v=abc 00:30-01:15", 30, 75),
            ("https://youtube.com/watch?v=abc 1:30 - 2:00", 90, 120),
            ("https://youtube.com/watch?v=abc 00:01:30-00:02:00", 90, 120),
            # Telefon klaviaturasi qisqa tireni uzunga almashtiradi. Kod
            # nuqtasi bilan yoziladi: matnda ular ajratib bo'lmas darajada
            # o'xshash va ruff ham shu sababdan ogohlantiradi.
            ("https://youtube.com/watch?v=abc 1:30\u20132:00", 90, 120),
            ("https://youtube.com/watch?v=abc 1:30\u20142:00", 90, 120),
            # Oraliq havoladan oldin ham kelishi mumkin.
            ("0:05-0:10 https://www.instagram.com/reel/Cabc/", 5, 10),
        ],
    )
    def test_parses(self, text: str, start: int, end: int) -> None:
        _, span = extract(text)
        assert span is not None
        assert (span.start_s, span.end_s) == (start, end)

    def test_removes_the_range_from_the_text(self) -> None:
        """Qolgan matn havola parseriga toza yetib borishi kerak."""
        cleaned, span = extract("https://youtube.com/watch?v=abc 00:30-01:15")
        assert span is not None
        assert cleaned == "https://youtube.com/watch?v=abc"

    def test_duration_is_the_difference(self) -> None:
        _, span = extract("x 1:00-1:30")
        assert span is not None
        assert span.duration_s == 30


class TestIgnoredPatterns:
    """Bularning hech biri oraliq EMAS — matn o'zgarmasligi kerak."""

    @pytest.mark.parametrize(
        "text",
        [
            "https://youtube.com/watch?v=abc",
            "https://youtu.be/a-b",
            # Yalang'och raqamlar ataylab qabul qilinmaydi.
            "https://youtube.com/watch?v=abc 90-120",
            "https://x.com/i/status/100-200",
            "Yil oralig'i 2024-2025 haqida",
            # Teskari va teng oraliq — ehtimol umuman oraliq emas.
            "x 2:00-1:00",
            "x 1:00-1:00",
        ],
    )
    def test_left_untouched(self, text: str) -> None:
        cleaned, span = extract(text)
        assert span is None
        assert cleaned == text
