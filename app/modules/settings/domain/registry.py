"""Ish vaqtida o'zgartiriladigan sozlamalar reyestri.

Loyihadagi **barcha** tunable qiymatlar shu yerda e'lon qilinadi. Biznes
mantiqida raqam yoki matn qiymati to'g'ridan-to'g'ri yozilmaydi — u har doim
`SettingsService` orqali kalit bo'yicha o'qiladi.

Bu yerdagi `default` — bu "hardcode" emas, balki **boshlang'ich qiymat**:
u bazaga urug' sifatida yoziladi va admin uni ish vaqtida, botni qayta ishga
tushirmasdan o'zgartirishi mumkin.

`.env` da faqat bazaga va Redis'ga yetib borish uchun kerak bo'lgan qiymatlar
qoladi (ularni bazada saqlab bo'lmaydi — tovuq va tuxum muammosi).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.constants import RICK_ROLL_URL
from app.shared.core.errors import SettingValidationError
from app.shared.i18n.catalog import CATALOG


class SettingType(StrEnum):
    """Sozlama qiymatining turi — validatsiya va admin UI shu asosda quriladi."""

    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    STR = "str"
    JSON = "json"
    LIST_INT = "list_int"
    LIST_STR = "list_str"


@dataclass(frozen=True, slots=True)
class SettingSpec:
    """Bitta sozlamaning to'liq ta'rifi."""

    key: str
    type: SettingType
    default: Any
    category: str
    description: str
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[Any, ...] | None = None
    secret: bool = False
    requires_restart: bool = False

    def copy_default(self) -> Any:
        """Standart qiymatning **nusxasini** qaytaradi.

        Ro'yxat va lug'at turlarida bu shart: chaqiruvchi qaytgan obyektni
        o'zgartirsa, reyestrdagi qiymat butun jarayon uchun buzilgan bo'lardi.
        """
        if isinstance(self.default, list):
            return list(self.default)
        if isinstance(self.default, dict):
            return dict(self.default)
        return self.default

    def parse(self, raw: str) -> Any:
        """Bazadagi matn ko'rinishini haqiqiy Python qiymatiga aylantiradi."""
        try:
            match self.type:
                case SettingType.INT:
                    value: Any = int(raw)
                case SettingType.FLOAT:
                    value = float(raw)
                case SettingType.BOOL:
                    lowered = raw.strip().lower()
                    if lowered in ("1", "true", "yes", "on"):
                        value = True
                    elif lowered in ("0", "false", "no", "off"):
                        value = False
                    else:
                        raise ValueError(f"mantiqiy qiymat kutildi, keldi: {raw!r}")
                case SettingType.STR:
                    value = raw
                case SettingType.JSON:
                    value = json.loads(raw)
                case SettingType.LIST_INT:
                    value = [int(p) for p in _split_list(raw)]
                case SettingType.LIST_STR:
                    value = _split_list(raw)
                case _:  # pragma: no cover — StrEnum to'liq qamrab olingan
                    raise ValueError(f"noma'lum tur: {self.type}")
        except (ValueError, json.JSONDecodeError) as exc:
            raise SettingValidationError(
                f"{self.key}: qiymatni {self.type} turiga aylantirib bo'lmadi ({exc})",
                key=self.key,
                raw=raw,
            ) from exc

        self.validate(value)
        return value

    def serialize(self, value: Any) -> str:
        """Python qiymatini bazada saqlash uchun matnga aylantiradi."""
        self.validate(value)
        match self.type:
            case SettingType.JSON:
                return json.dumps(value, ensure_ascii=False, sort_keys=True)
            case SettingType.LIST_INT | SettingType.LIST_STR:
                return ",".join(str(item) for item in value)
            case SettingType.BOOL:
                return "true" if value else "false"
            case _:
                return str(value)

    def validate(self, value: Any) -> None:
        """Qiymat chegaralar va ruxsat etilgan tanlovlarga mos kelishini tekshiradi."""
        expected = _PYTHON_TYPES[self.type]
        # `bool` — `int` ning avlodi, shuning uchun raqamli turlarda aniq rad etiladi.
        if self.type in (SettingType.INT, SettingType.FLOAT) and _is_bool(value):
            raise SettingValidationError(
                f"{self.key}: raqam kutildi, mantiqiy qiymat keldi", key=self.key
            )
        if not _matches(value, expected):
            raise SettingValidationError(
                f"{self.key}: {expected} kutildi, keldi {type(value).__name__}",
                key=self.key,
            )

        if self.type in (SettingType.INT, SettingType.FLOAT):
            number: float = value
            if self.minimum is not None and number < self.minimum:
                raise SettingValidationError(
                    f"{self.key}: qiymat {self.minimum} dan kichik bo'lmasligi kerak",
                    key=self.key,
                )
            if self.maximum is not None and number > self.maximum:
                raise SettingValidationError(
                    f"{self.key}: qiymat {self.maximum} dan katta bo'lmasligi kerak",
                    key=self.key,
                )

        if self.choices is not None:
            candidates: list[Any] = list(value) if self.type is SettingType.LIST_STR else [value]
            for item in candidates:
                if item not in self.choices:
                    raise SettingValidationError(
                        f"{self.key}: {item!r} ruxsat etilgan qiymatlar orasida yo'q "
                        f"({', '.join(map(str, self.choices))})",
                        key=self.key,
                    )


def _is_bool(value: Any) -> bool:
    """`isinstance` natijasini qaytaradi, chaqiruvchi turini toraytirmasdan."""
    return isinstance(value, bool)


def _matches(value: Any, expected: type | tuple[type, ...]) -> bool:
    """Qiymat kutilgan turga mos kelishini tekshiradi (tur toraytirilmaydi)."""
    return isinstance(value, expected)


_PYTHON_TYPES: Mapping[SettingType, type | tuple[type, ...]] = {
    SettingType.INT: int,
    SettingType.FLOAT: (int, float),
    SettingType.BOOL: bool,
    SettingType.STR: str,
    SettingType.JSON: (dict, list),
    SettingType.LIST_INT: list,
    SettingType.LIST_STR: list,
}


def _split_list(raw: str) -> list[str]:
    """`a, b , c` -> `['a', 'b', 'c']`; bo'sh satr -> `[]`."""
    stripped = raw.strip()
    if not stripped:
        return []
    if stripped.startswith("["):
        parsed = json.loads(stripped)
        if not isinstance(parsed, list):
            raise ValueError("JSON ro'yxat kutildi")
        return [str(item) for item in parsed]
    return [part.strip() for part in stripped.split(",") if part.strip()]


# --------------------------------------------------------------------------
# Reyestr
# --------------------------------------------------------------------------

PLATFORM_CHOICES: tuple[str, ...] = (
    "youtube",
    "instagram",
    "tiktok",
    "vk",
    "twitter",
    "facebook",
    "pinterest",
)

#: Platformalarning ko'rsatiladigan nomlari.
#: `capitalize()` "Youtube" va "Tiktok" beradi — brend nomlari noto'g'ri yoziladi.
PLATFORM_LABELS: dict[str, str] = {
    "youtube": "YouTube",
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "vk": "VK",
    "twitter": "X (Twitter)",
    "facebook": "Facebook",
    "pinterest": "Pinterest",
}

#: Maxsus emoji chiqmaganda o'rnida ko'rinadigan oddiy emoji.
#:
#: `<tg-emoji>` ichidagi matn — Telegram ikonkani ko'rsata olmasa aynan shu
#: chiqadi (pack o'chirilgan, eski klient, va h.k.). Shuning uchun bu yerda
#: pack mualliflarining alt'i emas (`socality` da ikkalasi ham 🌐,
#: `SocialmediaEmojiFTS` da to'rttasi ham 🪪) — ma'no jihatidan mos keladigani
#: tanlangan. Aks holda ishlamay qolgan holatda "Facebook" yonida 🪪 turardi.
PLATFORM_ICON_FALLBACK: dict[str, str] = {
    "youtube": "▶️",
    "instagram": "📷",
    "tiktok": "🎵",
    # VK uchun ko'k doira, Facebook uchun ko'k kitob tabiiyroq edi, lekin
    # ikkalasi ham `custom_emoji` seed'ida yo'q va qamrov testi ularni
    # to'sadi. Zaxira emoji deyarli hech qachon ko'rinmaydi, shuning uchun
    # seed'da bori olindi: Facebook so'zma-so'z "yuzlar kitobi", globus esa
    # umumiy tarmoq ma'nosini beradi.
    "vk": "🌐",
    "twitter": "✖️",
    "facebook": "📖",
    "pinterest": "📌",
}

#: Qo'llab-quvvatlanadigan tillar — katalogda nima bo'lsa, o'sha.
#:
#: Ilgari bu ro'yxat qo'lda yozilardi va katalog bilan sinxron turishi
#: `test_covers_every_configured_language` bilan majburlanardi. Yangi til
#: qo'shgan odam ikkinchi joyni unutsa, sozlama tilni rad etardi — xato
#: esa "nega ishlamayapti?" bo'lib chiqardi. Endi manba bitta.
LANGUAGE_CHOICES: tuple[str, ...] = tuple(CATALOG)

#: Telegram reaksiya sifatida faqat o'z ro'yxatidagi emojini qabul qiladi.
#: Bu ro'yxat jonli tekshirilgan: `✅` rad etiladi, quyidagilar o'tadi.
REACTION_CHOICES: tuple[str, ...] = (
    "👍",
    "🔥",
    "⚡",
    "🎉",
    "👏",
    "💯",
    "🤝",
    "👌",
    "🏆",
    "🆒",
    "❤",
    "👀",
    "",
)

QUALITY_CHOICES: tuple[str, ...] = ("144p", "240p", "360p", "480p", "720p", "1080p", "audio")


def _spec(*args: Any, **kwargs: Any) -> SettingSpec:
    return SettingSpec(*args, **kwargs)


_ALL_SPECS: tuple[SettingSpec, ...] = (
    # --- Limitlar (ADR-018) ---
    _spec(
        key="limits.group_daily_downloads",
        type=SettingType.INT,
        default=30,
        category="limits",
        description=(
            "Bitta guruhdan kuniga nechta yuklash. Shaxsiy limitdan alohida: "
            "u odamga, bu guruhga qo'yiladi — bitta guruh botni cheksiz "
            "ishlata olmasin. 0 — chegarasiz."
        ),
        minimum=0,
        maximum=10000,
    ),
    _spec(
        key="limits.free_daily_downloads",
        type=SettingType.INT,
        default=10,
        category="limits",
        description="Bepul foydalanuvchi uchun kunlik yuklashlar soni (0 = limitsiz).",
        minimum=0,
        maximum=10_000,
    ),
    _spec(
        key="limits.free_concurrent_jobs",
        type=SettingType.INT,
        default=1,
        category="limits",
        description="Bepul foydalanuvchi bir vaqtda bajara oladigan vazifalar soni.",
        minimum=1,
        maximum=100,
    ),
    _spec(
        key="limits.pro_daily_downloads",
        type=SettingType.INT,
        default=0,
        category="limits",
        description="PRO foydalanuvchi uchun kunlik limit (0 = limitsiz).",
        minimum=0,
        maximum=100_000,
    ),
    _spec(
        key="limits.global_concurrent_jobs",
        type=SettingType.INT,
        default=8,
        category="limits",
        description=(
            "Butun bot bo'yicha bir vaqtda bajariladigan yuklashlar soni. "
            "Foydalanuvchi boshiga chegara buni almashtirmaydi: 500 kishi "
            "bir vaqtda so'rasa, ular navbatga emas, shu chegaraga uriladi."
        ),
        minimum=1,
        maximum=200,
    ),
    _spec(
        key="limits.pro_concurrent_jobs",
        type=SettingType.INT,
        default=3,
        category="limits",
        description="PRO foydalanuvchi bir vaqtda bajara oladigan vazifalar soni.",
        minimum=1,
        maximum=100,
    ),
    _spec(
        key="limits.rate_limit_seconds",
        type=SettingType.FLOAT,
        default=2.0,
        category="limits",
        description="Ketma-ket so'rovlar orasidagi minimal interval (soniya).",
        minimum=0.0,
        maximum=3600.0,
    ),
    _spec(
        key="limits.max_file_size_mb",
        type=SettingType.INT,
        default=2000,
        category="limits",
        description="Yuboriladigan faylning maksimal hajmi (MB). Lokal Bot API bilan 2000.",
        minimum=1,
        maximum=2000,
    ),
    _spec(
        key="downloader.video_cover",
        type=SettingType.BOOL,
        default=True,
        category="downloader",
        description=(
            "Muqova manba thumbnail'idan olinsin — video uchun ham, MP3 uchun ham. "
            "O'chirilsa Telegram videoga tasodifiy kadr tanlaydi, audio muqovasiz qoladi."
        ),
    ),
    _spec(
        key="limits.referral_bonus_downloads",
        type=SettingType.INT,
        default=2,
        category="limits",
        description=(
            "Har bir taklif qilingan foydalanuvchi uchun kunlik limitga "
            "qo'shiladigan yuklash. 0 — taklif tizimi mukofotsiz ishlaydi."
        ),
        minimum=0,
        maximum=100,
    ),
    _spec(
        key="limits.referral_bonus_cap",
        type=SettingType.INT,
        default=20,
        category="limits",
        description=(
            "Takliflardan olinadigan qo'shimcha yuklashlarning eng ko'p soni. "
            "Chegarasiz bo'lsa bitta odam limitni butunlay chetlab o'tardi."
        ),
        minimum=0,
        maximum=1000,
    ),
    _spec(
        key="limits.min_free_disk_mb",
        type=SettingType.INT,
        default=5000,
        category="limits",
        description=(
            "Yuklashni boshlash uchun kerakli minimal bo'sh disk joyi (MB). "
            "0 — tekshiruv o'chiriladi."
        ),
        minimum=0,
        maximum=1_000_000,
    ),
    _spec(
        key="limits.temp_file_max_age_hours",
        type=SettingType.INT,
        default=6,
        category="limits",
        description=(
            "Vaqtinchalik yuklash fayli shu soatdan eski bo'lsa, "
            "ishga tushishda o'chiriladi (crash'dan qolgan qoldiqlar)."
        ),
        minimum=1,
        maximum=168,
    ),
    _spec(
        key="limits.job_timeout_seconds",
        type=SettingType.INT,
        default=600,
        category="limits",
        description="Bitta yuklash vazifasining maksimal bajarilish vaqti.",
        minimum=10,
        maximum=7200,
    ),
    # --- Kesh ---
    _spec(
        key="cache.enabled",
        type=SettingType.BOOL,
        default=True,
        category="cache",
        description="file_id keshini yoqish (o'chirilsa har so'rov qayta yuklanadi).",
    ),
    _spec(
        key="cache.ttl_days",
        type=SettingType.INT,
        default=365,
        category="cache",
        description=(
            "Yozuv shuncha kun ishlatilmasa o'chiriladi (0 = abadiy). "
            "0 da kesh cheksiz o'sadi: 100M yozuv ~26 GB."
        ),
        minimum=0,
        maximum=3650,
    ),
    _spec(
        key="cache.purge_max_seconds",
        type=SettingType.INT,
        default=300,
        category="cache",
        description=(
            "Kunlik kesh tozalashiga ajratilgan vaqt. Chegara tugasa qolgani "
            "ertangi yugurishga o'tadi — 100M yozuvli bazada birinchi tozalash "
            "aks holda ~80 daqiqa davom etardi."
        ),
        minimum=10,
        maximum=3600,
    ),
    _spec(
        key="cache.subscription_ttl_seconds",
        type=SettingType.INT,
        default=600,
        category="cache",
        description="Obuna tekshiruvi natijasining Redis'dagi muddati (ADR: 10 daqiqa).",
        minimum=0,
        maximum=86_400,
    ),
    # --- Gate (ADR-002, ADR-012) ---
    _spec(
        key="gate.enabled",
        type=SettingType.BOOL,
        default=True,
        category="gate",
        description="Homiy kanal gate'ini yoqish.",
    ),
    _spec(
        key="gate.slots",
        type=SettingType.INT,
        default=3,
        category="gate",
        description="Gate ekranida bir vaqtda ko'rsatiladigan homiy kanallar soni.",
        minimum=1,
        maximum=10,
    ),
    # --- PRO va to'lov (ADR-013) ---
    _spec(
        key="pro.price_stars",
        type=SettingType.INT,
        default=150,
        category="pro",
        description="PRO obunaning narxi Telegram Stars'da.",
        minimum=1,
        maximum=1_000_000,
    ),
    _spec(
        key="pro.price_uzs",
        type=SettingType.INT,
        default=20_000,
        category="pro",
        description="PRO obunaning narxi so'mda (Click/Payme/P2P uchun).",
        minimum=0,
        maximum=1_000_000_000,
    ),
    _spec(
        key="pro.duration_days",
        type=SettingType.INT,
        default=30,
        category="pro",
        description="PRO obuna muddati kunlarda.",
        minimum=1,
        maximum=3650,
    ),
    _spec(
        key="payments.stars_subscription",
        type=SettingType.BOOL,
        default=True,
        category="payments",
        description=(
            "PRO'ni takrorlanuvchi Stars obunasi qilib sotish. "
            "Telegram faqat 30 kunlik davrga ruxsat beradi, shuning uchun "
            "`pro.duration_days` 30 bo'lmasa bir martalik to'lovga qaytiladi."
        ),
    ),
    _spec(
        key="payments.methods_enabled",
        type=SettingType.LIST_STR,
        default=["stars", "click", "payme", "p2p_card"],
        category="payments",
        description="Yoqilgan to'lov usullari.",
        choices=("stars", "click", "payme", "p2p_card"),
    ),
    _spec(
        key="payments.external_page_url",
        type=SettingType.STR,
        default="https://tezsaver-pay.bugvector.uz",
        category="payments",
        description="Click/Payme/P2P uchun tashqi to'lov sahifasi (Telegram siyosati).",
    ),
    _spec(
        key="payments.paid_media_stars",
        type=SettingType.INT,
        default=15,
        category="payments",
        description="Bitta faylni Stars evaziga ochish narxi. 0 — sotuv o'chiriladi.",
        minimum=0,
        maximum=25_000,
    ),
    _spec(
        key="payments.free_quality_ceiling",
        type=SettingType.STR,
        default="720p",
        category="payments",
        description=(
            "Bepul foydalanuvchi uchun eng yuqori sifat. Undan yuqorisi Stars "
            "evaziga beriladi. Bo'sh qoldirilsa barcha sifat bepul."
        ),
    ),
    _spec(
        key="payments.p2p_receipt_retention_days",
        type=SettingType.INT,
        default=90,
        category="payments",
        description="P2P chek suratini saqlash muddati (kun).",
        minimum=1,
        maximum=3650,
    ),
    # --- Platformalar (ADR-020) ---
    _spec(
        key="platforms.enabled",
        type=SettingType.LIST_STR,
        default=list(PLATFORM_CHOICES),
        category="platforms",
        description="Qo'llab-quvvatlanadigan platformalar.",
        choices=PLATFORM_CHOICES,
    ),
    # --- Yuklovchi ---
    _spec(
        key="downloader.default_quality",
        type=SettingType.STR,
        default="720p",
        category="downloader",
        description="Foydalanuvchi tanlamagan holatdagi standart sifat.",
        choices=QUALITY_CHOICES,
    ),
    _spec(
        key="downloader.offered_qualities",
        type=SettingType.LIST_STR,
        default=["360p", "480p", "720p", "1080p", "audio"],
        category="downloader",
        description="Foydalanuvchiga taklif qilinadigan sifatlar.",
        choices=QUALITY_CHOICES,
    ),
    _spec(
        key="downloader.cookies_file",
        type=SettingType.STR,
        default="",
        category="downloader",
        description=(
            "Netscape formatidagi cookie faylining to'liq yo'li. YouTube "
            '"Sign in to confirm" uchun yagona yechim. Instagram avval '
            "anonim so'raladi, cookie (alohida burner akkaunt) faqat rad "
            "etilganda ishlatiladi: story, yosh cheklovi, limit, profil "
            "rasmi. Bo'sh qoldirilsa cookie ishlatilmaydi. Fayl FAQAT bot "
            "foydalanuvchisiga ochiq bo'lishi kerak (chmod 600) — ichida "
            "jonli sessiya bor. Bot uni faqat o'qiydi."
        ),
    ),
    _spec(
        key="downloader.subtitles",
        type=SettingType.BOOL,
        default=False,
        category="downloader",
        description=(
            "Video bilan birga subtitle fayli (.srt) yuborilsinmi. "
            "Manbadagi subtitle olinadi; YouTube'da avtomatik yaratilgani "
            "ham qabul qilinadi. Kesh hit'da subtitle bo'lmaydi \u2014 u "
            "videoning o'zi bilan birga saqlanmaydi."
        ),
    ),
    _spec(
        key="downloader.subtitle_langs",
        type=SettingType.LIST_STR,
        default=["uz", "ru", "en"],
        category="downloader",
        description=(
            "Subtitle qaysi tillarda qidiriladi, ustuvorlik tartibida. "
            "Topilganlarining barchasi yuboriladi."
        ),
    ),
    _spec(
        key="downloader.playlist_max_items",
        type=SettingType.INT,
        default=20,
        category="downloader",
        description=(
            "Playlist, karusel yoki highlight'dan nechta element yuklanadi. "
            "Instagram karuseli 2024 dan 20 tagacha bo'ladi. Telegram bitta "
            "media_group'da 10 tagacha qabul qiladi — elementlar guruhlarga "
            "bo'linadi. Chegara yuklashni manbadayoq to'xtatadi."
        ),
        minimum=1,
        maximum=50,
    ),
    _spec(
        key="downloader.socket_timeout",
        type=SettingType.INT,
        default=30,
        category="downloader",
        description="yt-dlp tarmoq kutish vaqti (soniya).",
        minimum=1,
        maximum=600,
    ),
    _spec(
        key="downloader.retries",
        type=SettingType.INT,
        default=3,
        category="downloader",
        description="yt-dlp qayta urinishlar soni.",
        minimum=0,
        maximum=20,
    ),
    _spec(
        key="downloader.trim_accurate",
        type=SettingType.BOOL,
        default=True,
        category="downloader",
        description=(
            "Video kesishda aniqlik. Yoqilganda qayta kodlanadi va so'ralgan "
            "vaqt aniq olinadi; o'chirilganda tez, lekin kesim eng yaqin kalit "
            "kadrga tushadi."
        ),
    ),
    _spec(
        key="downloader.h264_compat",
        type=SettingType.BOOL,
        default=True,
        category="downloader",
        description=(
            "Telegram o'ynamaydigan kodekni moslashtirish: VP9/AV1/HEVC -> H.264, "
            "Opus -> AAC. iPhone'dagi Telegram VP9 va AV1 ni o'ynamaydi, Opus'ni "
            "eshittirmaydi (Telegram-iOS #811, #2127). O'chirilsa fayl manbadagidek ketadi."
        ),
    ),
    _spec(
        key="downloader.h264_preset",
        type=SettingType.STR,
        default="veryfast",
        category="downloader",
        description=(
            "Kodek moslashda x264 preseti. veryfast: 18 soniyalik 720p klip ~1 s "
            "(24 yadroda o'lchangan)."
        ),
        choices=("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"),
    ),
    _spec(
        key="downloader.h264_crf",
        type=SettingType.INT,
        default=23,
        category="downloader",
        description=(
            "Kodek moslashda x264 sifati (CRF): kichigi sifatliroq va kattaroq. "
            "23 — x264 standarti."
        ),
        minimum=16,
        maximum=32,
    ),
    _spec(
        key="downloader.trim_preset",
        type=SettingType.STR,
        default="veryfast",
        category="downloader",
        description="Aniq kesishda x264 preseti (tezlik va hajm murosasi).",
        choices=(
            "ultrafast",
            "superfast",
            "veryfast",
            "faster",
            "fast",
            "medium",
            "slow",
        ),
    ),
    _spec(
        key="downloader.impersonate_target",
        type=SettingType.STR,
        default="chrome",
        category="downloader",
        description=(
            "curl-cffi taqlid qiladigan brauzer (Instagram/TikTok uchun). "
            "Masalan: chrome, chrome-110, safari, edge."
        ),
    ),
    _spec(
        key="downloader.impersonate_required",
        type=SettingType.BOOL,
        default=True,
        category="downloader",
        description="Instagram/TikTok uchun curl-cffi impersonation talab qilinsinmi.",
    ),
    # --- Reklama (ADR-014) ---
    _spec(
        key="ads.ab_sample_pct",
        type=SettingType.INT,
        default=20,
        category="ads",
        description="A/B testda variantlarga yuboriladigan ulush (foizda).",
        minimum=1,
        maximum=100,
    ),
    _spec(
        key="ads.audience_count_ttl_seconds",
        type=SettingType.INT,
        default=300,
        category="ads",
        description=(
            "Auditoriya sonini keshda ushlab turish muddati. Admin segment "
            "tanlaganda son har bosishda qayta sanaladi; `platforma` filtri "
            "bilan bu 30M yuklashda 10.8 soniya olardi. 0 = keshlamaslik."
        ),
        minimum=0,
        maximum=86_400,
    ),
    _spec(
        key="ads.recent_campaigns",
        type=SettingType.INT,
        default=5,
        category="ads",
        description="Admin panelida ko'rsatiladigan oxirgi kampaniyalar soni.",
        minimum=1,
        maximum=50,
    ),
    _spec(
        key="ads.delivery_retention_days",
        type=SettingType.INT,
        default=90,
        category="ads",
        description=(
            "Yetkazish yozuvlarini saqlash muddati (kun). Har kampaniya har "
            "foydalanuvchi uchun bitta qator yozadi — 10M auditoriyada 1.5 GB."
        ),
        minimum=1,
        maximum=3650,
    ),
    _spec(
        key="ads.enabled",
        type=SettingType.BOOL,
        default=True,
        category="ads",
        description="Reklama broadcast tizimini yoqish.",
    ),
    _spec(
        key="ads.max_per_user_per_day",
        type=SettingType.INT,
        default=3,
        category="ads",
        description="Bir foydalanuvchiga kuniga yuboriladigan maksimal reklama soni.",
        minimum=0,
        maximum=100,
    ),
    _spec(
        key="ads.attach_to_media",
        type=SettingType.BOOL,
        default=False,
        category="ads",
        description="Reklamani media xabari bilan birga yuborish (A1 anti-naqsh).",
    ),
    _spec(
        key="ads.max_per_user_per_week",
        type=SettingType.INT,
        default=7,
        category="ads",
        description="Bir foydalanuvchiga haftasiga maksimal reklama soni (0 = cheksiz).",
        minimum=0,
        maximum=100,
    ),
    _spec(
        key="ads.quiet_hours_enabled",
        type=SettingType.BOOL,
        default=False,
        category="ads",
        description="Sokin soatlarda reklama yuborilmasin.",
    ),
    _spec(
        key="ads.quiet_hours_start",
        type=SettingType.INT,
        default=23,
        category="ads",
        description="Sokin soat boshlanishi (0-23, foydalanuvchi timezone).",
        minimum=0,
        maximum=23,
    ),
    _spec(
        key="ads.quiet_hours_end",
        type=SettingType.INT,
        default=8,
        category="ads",
        description="Sokin soat tugashi (0-23).",
        minimum=0,
        maximum=23,
    ),
    _spec(
        key="ads.default_timezone",
        type=SettingType.STR,
        default="Asia/Tashkent",
        category="ads",
        description="Timezone yo'q foydalanuvchilar uchun default mintaqa.",
    ),
    _spec(
        key="ads.messages_per_second",
        type=SettingType.INT,
        default=25,
        category="ads",
        description=(
            "Tarqatish tezligi. Telegram bepul chegarasi 30/s; undan "
            "yuqorisi uchun `ads.allow_paid_broadcast` yoqilgan bo'lishi "
            "va bot balansida Stars bo'lishi shart (har xabar 0.1 Stars)."
        ),
        minimum=1,
        maximum=1000,
    ),
    _spec(
        key="ads.allow_paid_broadcast",
        type=SettingType.BOOL,
        default=False,
        category="ads",
        description="Telegram allow_paid_broadcast (1000 msg/s) yoqilsinmi.",
    ),
    _spec(
        key="ads.api_token",
        type=SettingType.STR,
        default="",
        category="ads",
        description="Tashqi API trigger uchun maxfiy token.",
        secret=True,
    ),
    # --- Maxfiy sozlamalar ---
    # `secret=True`: admin panelda qiymat ko'rsatilmaydi, faqat yozish mumkin.
    _spec(
        key="payments.click_secret",
        type=SettingType.STR,
        default="",
        category="payments",
        description="Click to'lov tizimi maxfiy kaliti.",
        secret=True,
    ),
    _spec(
        key="payments.payme_secret",
        type=SettingType.STR,
        default="",
        category="payments",
        description="Payme to'lov tizimi maxfiy kaliti.",
        secret=True,
    ),
    _spec(
        key="payments.p2p_card_number",
        type=SettingType.STR,
        default="",
        category="payments",
        description="P2P o'tkazma uchun karta raqami.",
        secret=True,
    ),
    _spec(
        key="payments.p2p_card_holder",
        type=SettingType.STR,
        default="",
        category="payments",
        description="P2P karta egasining ismi.",
    ),
    # --- Interfeys ---
    _spec(
        key="ui.default_language",
        type=SettingType.STR,
        default="uz",
        category="ui",
        description="Standart til.",
        choices=LANGUAGE_CHOICES,
    ),
    _spec(
        key="ui.available_languages",
        type=SettingType.LIST_STR,
        default=list(LANGUAGE_CHOICES),
        category="ui",
        description="Foydalanuvchiga taklif qilinadigan tillar.",
        choices=LANGUAGE_CHOICES,
    ),
    _spec(
        key="service.slot_sweep_seconds",
        type=SettingType.INT,
        default=3600,
        category="service",
        description=(
            "Muddati tugagan homiy slotlari shu oraliqda bir marta tekshiriladi. "
            "0 — tekshiruv o'chiriladi."
        ),
        minimum=0,
        maximum=86_400,
    ),
    _spec(
        key="cache.inline_seconds",
        type=SettingType.INT,
        default=300,
        category="cache",
        description=(
            "Telegram inline natijani shu muddat keshda saqlaydi. 0 — har safar bizdan so'raydi."
        ),
        minimum=0,
        maximum=86_400,
    ),
    _spec(
        key="cache.known_chats_ttl_seconds",
        type=SettingType.INT,
        default=300,
        category="cache",
        description=(
            "Homiy kanallari ro'yxati Redis'da shu muddat saqlanadi. "
            "0 — har safar bazadan o'qiladi."
        ),
        minimum=0,
        maximum=86_400,
    ),
    _spec(
        key="ui.social_proof_min",
        type=SettingType.INT,
        default=1000,
        category="ui",
        description=(
            "Kesh statistikasi `/start` da shu sondan boshlab ko'rsatiladi. "
            "Kichik raqam isbot emas, aksincha — bot ishlatilmasligini aytadi."
        ),
        minimum=0,
        maximum=10_000_000,
    ),
    _spec(
        key="ui.demo_url",
        type=SettingType.STR,
        default=RICK_ROLL_URL,
        category="ui",
        description=(
            '"Namunani ko\'rish" tugmasi shu havolani yuklaydi. Birinchi '
            "bosishdan keyin u keshda qoladi va darhol keladi. "
            "Bo'sh qoldirilsa tugma ko'rsatilmaydi."
        ),
    ),
    _spec(
        key="ui.progress_draft",
        type=SettingType.BOOL,
        default=True,
        category="ui",
        description=(
            'Yuklash foizi native "yozmoqda" pufagida ko\'rsatilsinmi '
            "(Bot API 9.5 `sendMessageDraft`). O'chirilsa xabarning o'zi "
            "tahrirlanadi — bu chat tarixiga tushadi va FloodWait xavfini "
            "oshiradi."
        ),
    ),
    _spec(
        key="ui.progress_interval_seconds",
        type=SettingType.INT,
        default=4,
        category="ui",
        description=(
            'Yuklash paytida "video yubormoqda" indikatori shu oraliqda '
            "takrorlanadi. Telegram uni 5 soniyada o'chiradi. 0 — o'chiriladi."
        ),
        minimum=0,
        maximum=60,
    ),
    _spec(
        key="ui.progress_step_percent",
        type=SettingType.INT,
        default=25,
        category="ui",
        description=(
            "Yuklash foizi xabarda shu qadam bilan yangilanadi. Kichik qadam "
            "ko'p `editMessageText` chaqiruvi degani — FloodWait xavfi. "
            "0 — foiz ko'rsatilmaydi."
        ),
        minimum=0,
        maximum=50,
    ),
    _spec(
        key="ui.platform_icons",
        type=SettingType.LIST_STR,
        default=[
            "youtube:5449624207912615911",
            "instagram:5449815866533231462",
            "tiktok:5431397474809959197",
            "vk:5431800437231607612",
            "twitter:5431841213651115412",
            "facebook:5431760038769219549",
            "pinterest:5449836486671217783",
        ],
        category="ui",
        description=(
            "Platforma logolari: `kod:custom_emoji_id`. Bo'sh qoldirilsa "
            "ikonkasiz ro'yxat chiqadi. ID begona pack'dan olingani uchun "
            "u yerdan o'chirilishi mumkin — shunda zaxira emoji ko'rinadi."
        ),
    ),
    _spec(
        key="ui.follow_client_language",
        type=SettingType.BOOL,
        default=True,
        category="ui",
        description=(
            "Til TANLANMAGAN bo'lsa Telegram ilovasining tili ishlatilsin. "
            "Tanlangan til har doim ustun turadi va `/start` baribir "
            "so'raydi — bu faqat javob bermay turishning o'rniga. "
            "O'chirilganda har doim `ui.default_language` beriladi."
        ),
    ),
    _spec(
        key="ui.active_window_days",
        type=SettingType.INT,
        default=7,
        category="ui",
        description="Foydalanuvchi shu kun ichida ko'ringan bo'lsa faol hisoblanadi.",
        minimum=1,
        maximum=365,
    ),
    _spec(
        key="ui.recent_failures",
        type=SettingType.INT,
        default=5,
        category="ui",
        description=(
            "Admin panelida ko'rsatiladigan oxirgi nosozliklar soni. "
            "Xom xato matni bilan birga chiqadi — yig'ma son qaysi "
            "toifa ekanini aytadi, bu esa nega ekanini."
        ),
        minimum=0,
        maximum=20,
    ),
    _spec(
        key="ui.stats_live_max_seconds",
        type=SettingType.FLOAT,
        default=3.0,
        category="ui",
        description=(
            "Panel raqamlarini jonli hisoblash chegarasi. Oxirgi hisoblash "
            "shundan uzoq davom etgan bo'lsa panel kunlik nusxani o'qiydi "
            "(Telegram javobni ~10 soniya kutadi)."
        ),
        minimum=0.1,
        maximum=10.0,
    ),
    _spec(
        key="ui.done_reaction",
        type=SettingType.STR,
        default="👍",
        category="ui",
        description=(
            "Yuklash tugagach foydalanuvchi havolasiga qo'yiladigan reaksiya. "
            "Bo'sh qoldirilsa reaksiya qo'yilmaydi."
        ),
        choices=REACTION_CHOICES,
    ),
    _spec(
        key="ui.rich_emoji",
        type=SettingType.BOOL,
        default=True,
        category="ui",
        description=(
            "Xabar matnidagi emojini animatsiyali Premium ikonkaga almashtirish. "
            "Tugma matniga qo'llanmaydi — u yerda Telegram entity'ni qo'llamaydi."
        ),
    ),
    _spec(
        key="ui.send_effect_id",
        type=SettingType.STR,
        default="5104841245755180586",
        category="ui",
        description=(
            "Fayl yuborilganda ko'rsatiladigan Telegram effekti ID'si. "
            "Bo'sh qoldirilsa effekt ishlatilmaydi."
        ),
    ),
    _spec(
        key="ui.payment_queue_size",
        type=SettingType.INT,
        default=20,
        category="ui",
        description="Admin panelda bir sahifada ko'rsatiladigan to'lovlar soni.",
        minimum=1,
        maximum=100,
    ),
    _spec(
        key="ui.history_page_size",
        type=SettingType.INT,
        default=10,
        category="ui",
        description="Yuklashlar tarixida bir sahifadagi yozuvlar soni.",
        minimum=1,
        maximum=100,
    ),
    # --- Xizmat holati ---
    _spec(
        key="service.send_attempts",
        type=SettingType.INT,
        default=3,
        category="service",
        description=(
            "Telegram tezlik chegarasiga tushganda media yuborishga necha marta "
            "urinish (kutish vaqtini Telegram o'zi aytadi)."
        ),
        minimum=1,
        maximum=10,
    ),
    _spec(
        key="service.maintenance_mode",
        type=SettingType.BOOL,
        default=False,
        category="service",
        description="Texnik ishlar rejimi — adminlardan boshqa hamma bloklanadi.",
    ),
    _spec(
        key="service.use_worker",
        type=SettingType.BOOL,
        default=False,
        category="service",
        description=(
            "Yuklashlarni arq worker'ga yuborish. O'chirilganda yuklash bot "
            "jarayonida bajariladi — worker ishga tushirilmagan bo'lsa shu kerak."
        ),
    ),
    _spec(
        key="service.log_level",
        type=SettingType.STR,
        default="INFO",
        category="service",
        description="Log darajasi — o'zgartirilganda loglash qayta sozlanadi.",
        choices=("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"),
    ),
    _spec(
        key="service.admin_ids",
        type=SettingType.LIST_INT,
        default=[],
        category="service",
        description="Qo'shimcha adminlar (bootstrap adminlarga qo'shiladi).",
    ),
    _spec(
        key="legal.privacy_url",
        type=SettingType.STR,
        default="",
        category="legal",
        description=(
            "Maxfiylik siyosati havolasi. `/help` oxirida shu havola "
            "ko'rsatiladi; bo'sh qoldirilsa qator umuman chiqmaydi. "
            "Matn `docs/privacy-policy.md` da — uni ochiq manzilga qo'yib, "
            "o'sha URL shu yerga yoziladi. BotFather'dagi \"Privacy Policy\" "
            "maydoniga ham shu havolani qo'ying."
        ),
    ),
    _spec(
        key="legal.terms_url",
        type=SettingType.STR,
        default="",
        category="legal",
        description=(
            "Foydalanish shartlari havolasi. `/help` oxirida maxfiylik "
            "siyosatidan keyin ko'rsatiladi; bo'sh qoldirilsa qator chiqmaydi. "
            "Matn `docs/terms-of-service.md` da."
        ),
    ),
)

REGISTRY: Mapping[str, SettingSpec] = {spec.key: spec for spec in _ALL_SPECS}

CATEGORIES: tuple[str, ...] = tuple(dict.fromkeys(spec.category for spec in _ALL_SPECS))


def get_spec(key: str) -> SettingSpec:
    """Kalit bo'yicha ta'rifni qaytaradi.

    Raises:
        SettingNotRegisteredError: kalit reyestrda yo'q.
    """
    from app.shared.core.errors import SettingNotRegisteredError

    try:
        return REGISTRY[key]
    except KeyError as exc:
        raise SettingNotRegisteredError(
            f"'{key}' sozlamasi reyestrda e'lon qilinmagan", key=key
        ) from exc


def specs_by_category(category: str) -> tuple[SettingSpec, ...]:
    """Berilgan toifadagi barcha sozlamalarni qaytaradi."""
    return tuple(spec for spec in _ALL_SPECS if spec.category == category)
