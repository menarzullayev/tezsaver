"""Premium (custom) emoji — matndagi emojini animatsiyali ikonkaga almashtiradi.

Manba: `TgAndroidIcons` (210 ta animatsiyali ikonka) va `FlagsEmoji`
(248 ta bayroq, ular ham animatsiyali). Bayroqlarning hammasi olingan:
yangi til qo'shilganda uning bayrog'i uchun ID qidirish kerak bo'lmasin
— aks holda tugma qo'shnilaridan boshqacha ko'rinadi. `RestrictedEmoji`
ataylab ishlatilmaydi — undagi tasvirlar oddiy emojidan farq qilmaydi.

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

__all__ = ["decorate", "icon_id", "load_seed", "split_icon"]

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
    # Packda yo'q, lekin ma'no jihatidan eng yaqini bor.
    "←": "⬅️",
    "✖": "❌",
    "🆔": "🪪",
    # `⏹` (to'xtatish) uchun packda kvadrat yo'q. `🔴` doira — u yozib olishni
    # bildiradi, shuning uchun taqiq belgisi tanlandi.
    "⏹": "🚫",
    # `💡` (maslahat) uchun lampochka yo'q; `🪄` "kichik hiyla" ma'nosini beradi.
    "💡": "🪄",
    "⏳": "⏲️",
    # `⏩` "1x tezlik" ikonkasi bo'lib chiqdi — namuna uchun film kadri to'g'riroq.
    "▶": "🎞",
    # Packda yo'q, lekin platforma matnlarida ishlatiladi (2026-09-07 audit).
    "⏸": "⏲️",
    "📚": "📖",
    "🎯": "🎲",
    "👀": "👁",
    "🏆": "🥇",
    "👌": "👍",
    "👏": "👋",
    "💯": "✅",
    "🤝": "👍",
    "🆒": "⭐",
}

#: Bayroqlar ikki kod nuqtasidan iborat, shuning uchun ular alohida va
#: uzunroq bo'lgani uchun birinchi qidiriladi.
_PATTERN = re.compile(
    # Bayroq — ikkita regional indikator, shuning uchun birinchi qidiriladi.
    "[\U0001f1e6-\U0001f1ff]{2}"
    # `\u2300-\u23ff` va `\u25a0-\u25ff` ataylab: `⏳`, `▶` va `⏸`
    # aynan o'sha bloklarda va ilgari umuman ushlanmasdi.
    # `\U0001f100-\U0001f1e5` — 🆔 🆕 🆒 kabi belgilar. Bayroq diapazoni
    # (`\U0001f1e6` dan) bu yerga kirmaydi: u yuqorida juftlik sifatida
    # qidiriladi va yolg'iz indikator emoji emas.
    "|[\U0001f100-\U0001f1e5\U0001f300-\U0001faff"
    "\u2190-\u21ff\u2300-\u23ff\u25a0-\u25ff\u2600-\u27bf\u2b00-\u2bff]\ufe0f?"
)


#: Allaqachon `<tg-emoji>` ichida turgan bo'lak.
#:
#: Matnga tayyor teg qo'yiladigan joy bor — platforma logolari
#: (`start_screen.platform_labels`). U yerda ID matnning o'zida keladi,
#: chunki seed `alt -> ID` bo'yicha kalitlanadi va bitta alt'ga bitta ID
#: to'g'ri keladi: to'rtta har xil logo bir xil 🪪 alt'iga ega bo'lsa,
#: seed ularni ajrata olmaydi.
#:
#: Bu bo'laklar bezatilmaydi. Aks holda ichidagi emoji ikkinchi marta
#: o'raladi va Telegram ichma-ich teglarni qabul qilmaydi.
_TAGGED = r"<tg-emoji\b[^>]*>.*?</tg-emoji>"


#: Iqtibos — manbadan kelgan BEGONA matn: Instagram posti, YouTube tavsifi.
#:
#: Bezalmaydi. `_SUBSTITUTES` bizning interfeys uchun tanlangan: muallifning
#: `💡` si `🪄` ga, `⏹` i `🚫` ga aylanib, matnning ma'nosi o'zgarardi.
#: Qolaversa almashtirish uzunlikni oshiradi (`→` bir belgi, `➡️` ikki), post
#: matni esa caption'ni 1024 belgigacha to'ldiradi — ortiqcha bitta belgi
#: butun yuborishni `message caption is too long` bilan yiqitardi.
_QUOTED = r"<blockquote\b[^>]*>.*?</blockquote>"


#: Bezash uchun: avval teglangan bo'lak va iqtibos, keyin yakka emoji.
_DECORATE = re.compile(f"{_TAGGED}|{_QUOTED}|{_PATTERN.pattern}", re.DOTALL)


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
    return _resolve(emoji)[0]


def _resolve(emoji: str) -> tuple[str | None, str]:
    """`(custom_emoji_id, ko'rinadigan matn)`.

    Almashtirilganda ko'rinadigan matn ham almashadi. Telegram `<tg-emoji>`
    ichida **haqiqiy emoji** talab qiladi va `✓` (U+2713) bilan `→` (U+2192)
    emoji emas — matn belgisi. Ularni o'z holicha qoldirish
    `ENTITY_TEXT_INVALID` beradi, ya'ni butun xabar ketmaydi.
    """
    table = load_seed()
    key = emoji.translate(_VS)
    if key in table:
        return table[key], emoji
    swap = _SUBSTITUTES.get(key)
    if swap is None:
        return None, emoji
    cid = table.get(swap.translate(_VS))
    return (cid, swap) if cid else (None, emoji)


def decorate(text: str) -> str:
    """Matndagi emojilarni `<tg-emoji>` teglariga o'raydi.

    Faqat HTML `parse_mode` bilan yuborilayotgan matn uchun. Topilmagan
    emoji o'z holicha qoladi — ya'ni eng yomon holat hozirgi ko'rinish.

    Matnda allaqachon teglangan bo'lak bo'lsa, u tegilmay o'tkaziladi.
    Iqtibos (`<blockquote>`) ichi ham tegilmaydi — u begona matn.
    """

    def _wrap(match: re.Match[str]) -> str:
        raw = match.group(0)
        if raw.startswith("<"):
            return raw
        cid, shown = _resolve(raw)
        return f'<tg-emoji emoji-id="{cid}">{shown}</tg-emoji>' if cid else raw

    return _DECORATE.sub(_wrap, text)


def split_icon(label: str) -> tuple[str, str | None]:
    """Tugma yorlig'ini `(matn, icon_custom_emoji_id)` ga ajratadi.

    Faqat **boshidagi** emoji ajratiladi: `icon_custom_emoji_id` bitta
    o'ringa ega, matn o'rtasidagi emoji esa o'z joyida qolishi kerak.

    Tugmada `<tg-emoji>` ishlamaydi — u yerda entity yo'q. Telegram buning
    o'rniga alohida maydon beradi, ya'ni emoji matndan olib tashlanadi.

    Yorliq FAQAT emojidan iborat bo'lsa u tegilmaydi. Aks holda matn bo'sh
    qolardi va Telegram butun so'rovni rad etardi: "inline keyboard button
    text must be non-empty". Admin panelidagi `✏️` va `↩️` tugmalari aynan
    shunday edi va har bir sozlama ekrani ochilmasdi.
    """
    match = _PATTERN.match(label)
    if match is None:
        return label, None
    rest = label[match.end() :].lstrip()
    if not rest:
        return label, None
    cid, _ = _resolve(match.group(0))
    if cid is None:
        return label, None
    return rest, cid
