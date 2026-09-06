"""Premium (custom) emoji — matndagi emojini animatsiyali ikonkaga almashtiradi.

Manba: `TgAndroidIcons` (210 ta animatsiyali ikonka) va til bayroqlari uchun
`FlagsEmoji` dan uchta ID. `RestrictedEmoji` ataylab ishlatilmaydi — undagi
tasvirlar oddiy emojidan farq qilmaydi, ya'ni hech narsa qo'shmaydi.

Ikkita nozik joy bor:

1. **Variation selector.** `⭐` va `⭐️` — Unicode'da har xil satr. Katalogda
   biri, packda ikkinchisi bo'lishi mumkin, shuning uchun ikkala tomon ham
   normallashtiriladi. Busiz eng ko'p ishlatiladigan beshta belgi "yo'q"
   bo'lib chiqardi.

2. **Tugma matni.** Inline tugmada entity bo'lmaydi, ya'ni u yerga teg
   qo'yilsa foydalanuvchi `<tg-emoji…>` so'zini o'qiydi. Shuning uchun bu
   modul o'zi hech narsani chaqirmaydi — uni faqat chiquvchi so'rov
   middleware'i `text`/`caption` uchun ishlatadi.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

__all__ = ["decorate", "icon_id", "load_seed"]

_SEED = Path(__file__).parent / "seed" / "custom_emoji.json"

#: Variation selector'lar va keycap qo'shimchasi.
_VS = str.maketrans("", "", "️︎⃣")

#: Packda aynan yo'q, lekin ma'no jihatidan mos keladigan almashtirishlar.
#: O'ng tomondagilar `TgAndroidIcons` da mavjudligi tekshirilgan.
_SUBSTITUTES = {
    "✓": "✔️",
    "📭": "📥",
    "↩": "🔄",
    "📣": "📢",
    "🏢": "🏪",
    "⛔": "🚫",
    "♻": "🔄",
    "🌍": "🌐",
    "🕘": "🕓",
    "→": "➡️",
    "📋": "🗒",
}

#: Bayroqlar ikki kod nuqtasidan iborat, shuning uchun ular alohida va
#: uzunroq bo'lgani uchun birinchi qidiriladi.
_PATTERN = re.compile("[\U0001f1e6-\U0001f1ff]{2}|[\U0001f300-\U0001faff☀-➿←-⇿⬀-⯿]️?")


@lru_cache(maxsize=1)
def load_seed() -> dict[str, str]:
    """`alt → custom_emoji_id`, normallashtirilgan kalitlar bilan."""
    raw = json.loads(_SEED.read_text(encoding="utf-8"))
    table: dict[str, str] = {}
    for alt, cid in raw["emojis"].items():
        table.setdefault(alt.translate(_VS), str(cid))
    return table


def icon_id(emoji: str) -> str | None:
    """Emoji uchun `custom_emoji_id`; topilmasa `None`."""
    table = load_seed()
    key = emoji.translate(_VS)
    if key in table:
        return table[key]
    swap = _SUBSTITUTES.get(key)
    return table.get(swap.translate(_VS)) if swap else None


def decorate(text: str) -> str:
    """Matndagi emojilarni `<tg-emoji>` teglariga o'raydi.

    Faqat HTML `parse_mode` bilan yuborilayotgan matn uchun. Topilmagan
    emoji o'z holicha qoladi — ya'ni eng yomon holat hozirgi ko'rinish.
    """

    def _wrap(match: re.Match[str]) -> str:
        raw = match.group(0)
        cid = icon_id(raw)
        return f'<tg-emoji emoji-id="{cid}">{raw}</tg-emoji>' if cid else raw

    return _PATTERN.sub(_wrap, text)
