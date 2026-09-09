"""Havola yonidagi vaqt oralig'ini tanib oladi.

Foydalanuvchi yuklashdan oldin bo'lakni ko'rsatishi mumkin:

    https://youtube.com/watch?v=abc 00:30-01:15

Alohida buyruq yoki tugma oqimi ataylab yo'q: bot "havola = buyruq"
tamoyilida ishlaydi va yuborilgan faylni keyin kesish `file_id` ni
Telegram'dan qayta yuklab olishni talab qilardi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: `1:30-2:00`, `00:01:30 - 00:02:00`. Uzun tirelar ham qabul qilinadi
#: (U+2013 va U+2014) — telefon klaviaturasi qisqa tireni ko'pincha
#: avtomatik almashtiradi.
#:
#: Ikki tomonda ham `:` MAJBURIY. Yalang'och raqamlar (`90-120`) ataylab
#: qabul qilinmaydi: ular havola ichidagi `/100-200/` yoki sarlavhadagi
#: `2024-2025` bilan chalkashardi va bir marta noto'g'ri tanish butun
#: yuklashni buzardi. `1:30` yozish arzon, xato esa qimmat.
#: Oddiy, en va em tire. Kod nuqtasi bilan yoziladi: telefon klaviaturasi
#: qisqa tireni ko'pincha uzunga almashtiradi, matnda esa ular ajratib
#: bo'lmaydigan darajada o'xshash.
_DASHES = "-\u2013\u2014"
#: `ss:ss` yoki `hh:mm:ss` — kamida bitta ikki nuqta.
_PART = r"\d{1,2}(?::\d{1,2}){1,2}"
_RANGE = re.compile(rf"(?<![\w:])({_PART})\s*[{_DASHES}]\s*({_PART})(?![\w:])")


@dataclass(frozen=True, slots=True)
class TimeRange:
    """Sekundlarda ifodalangan oraliq."""

    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        """Bo'lak uzunligi."""
        return self.end_s - self.start_s


def _to_seconds(value: str) -> float:
    """`ss`, `mm:ss` yoki `hh:mm:ss` ni sekundga aylantiradi."""
    parts = [int(part) for part in value.split(":")]
    total = 0.0
    for part in parts:
        total = total * 60 + part
    return total


def extract(text: str) -> tuple[str, TimeRange | None]:
    """Matndan oraliqni ajratadi.

    Returns:
        `(oraliqsiz matn, oraliq)`. Oraliq topilmasa yoki mantiqan
        noto'g'ri bo'lsa ikkinchi qiymat `None` va matn o'zgarmaydi —
        havola baribir ishlashi kerak, bir belgi xato bo'lgani uchun
        butun so'rovni rad etish qo'pol bo'lardi.
    """
    match = _RANGE.search(text)
    if match is None:
        return text, None

    start, end = _to_seconds(match.group(1)), _to_seconds(match.group(2))
    # Teng yoki teskari oraliq — ehtimol bu umuman oraliq emas (masalan
    # sarlavhadagi `2024-2025`). Matnni tegmasdan qoldiramiz.
    if end <= start:
        return text, None

    cleaned = (text[: match.start()] + " " + text[match.end() :]).strip()
    return cleaned, TimeRange(start_s=start, end_s=end)
