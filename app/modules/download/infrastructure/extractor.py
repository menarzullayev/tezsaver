"""yt-dlp ustidagi qatlam.

Barcha parametrlar (format, kutish vaqti, qayta urinishlar, impersonation)
sozlamalardan **ish vaqtida** o'qiladi — admin ularni botni qayta ishga
tushirmasdan o'zgartira oladi.

Tarmoqqa chiqadigan qism (`probe`, `download`) alohida ajratilgan, shuning
uchun parametr qurish mantiqi tarmoqsiz to'liq sinovdan o'tkaziladi.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import cache, partial
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.modules.download.infrastructure.media_tools import (
    MediaToolError,
    make_compatible,
    probe_dimensions,
    to_jpeg,
)
from app.modules.download.infrastructure.url_parser import instagram_profile
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import (
    AuthRequiredError,
    ExtractorError,
    GeoBlockedError,
    MediaNotFoundError,
    MediaTooLargeError,
    NetworkUnreachableError,
    NoDiskSpaceError,
    PlatformRateLimitError,
)

logger = structlog.get_logger(__name__)

#: Sifat nomidan yt-dlp format selektoriga xarita. QAYSI format olinishini
#: esa `QUALITY_SORT` hal qiladi.
#:
#: `bestvideo*+bestaudio` video va audioni alohida olib ffmpeg bilan
#: birlashtiradi (YouTube DASH shunday tarqatiladi). `/best` — zaxira: ba'zi
#: platformalar (masalan Facebook) formatni hech qanday o'lchamsiz qaytaradi
#: va unda ham yuklash bo'lishi kerak. Hajm chegarasi `max_filesize` orqali
#: baribir qo'llanadi, ya'ni zaxira xavfsiz.
QUALITY_FORMATS: dict[str, str] = {
    "144p": "bestvideo*+bestaudio/best",
    "240p": "bestvideo*+bestaudio/best",
    "360p": "bestvideo*+bestaudio/best",
    "480p": "bestvideo*+bestaudio/best",
    "720p": "bestvideo*+bestaudio/best",
    "1080p": "bestvideo*+bestaudio/best",
    "audio": "bestaudio/best",
}

#: Har video sifati uchun yt-dlp `format_sort`. Tartib — ustuvorlik:
#:
#: 1. `res:N` — o'lcham KICHIK tomon bo'yicha (yt-dlp'da `min(height, width)`).
#:    Ilgari `bestvideo[height<=N]` edi: vertikal 720x1280 reel'ning balandligi
#:    1280, ya'ni u "720p" ga sig'masdi va 2026-09-11 dagi RAW o'lchovda
#:    Instagram 720p so'ragan foydalanuvchiga 312x554 berardi.
#: 2. `vcodec:h264` — bir xil o'lchamda H.264. YouTube standart saralashda AV1
#:    ni, Instagram DASH esa VP9 ni beradi — iPhone'dagi Telegram ikkalasini
#:    ham o'ynamaydi (Telegram-iOS #811, #2127). VK'da `res` yolg'iz kodeki
#:    noma'lum formatni tanlardi — bu maydon uni ham to'g'rilaydi.
#: 3. `acodec:aac` — YouTube `bestaudio` si Opus, u ham iPhone'da eshitilmaydi.
#:
#: Narxi o'lchangan: YouTube 720p AV1+Opus 21.0 MB -> H.264+AAC 29.9 MB.
#: H.264 umuman bo'lmasa (Instagram'ning ba'zi postlari) fayl yuklangach
#: `media_tools.make_compatible` bilan o'giriladi.
QUALITY_SORT: dict[str, tuple[str, ...]] = {
    quality: (f"res:{quality[:-1]}", "vcodec:h264", "acodec:aac")
    for quality in ("144p", "240p", "360p", "480p", "720p", "1080p")
}

#: Impersonation talab qiladigan platformalar (curl-cffi kerak).
IMPERSONATE_PLATFORMS = frozenset({"instagram", "tiktok"})


@dataclass(frozen=True, slots=True)
class MediaFormat:
    """Bitta yuklab olinadigan format."""

    format_id: str
    quality: str
    ext: str
    filesize: int | None
    height: int | None
    is_audio_only: bool
    width: int | None = None
    vcodec: str | None = None
    acodec: str | None = None

    @property
    def res(self) -> int | None:
        """Kichik tomon — "720p" aslida shu ma'noni anglatadi.

        Vertikal videoda balandlik UZUN tomon: 720x1280 reel "1280p" emas,
        720p. `height` bo'yicha taqqoslash 2026-09-11 da Instagram'da
        720p so'ragan foydalanuvchiga 360x640 berardi. yt-dlp'ning `res`
        saralash maydoni ham aynan `min(height, width)` (utils/_utils.py).
        """
        dims = [d for d in (self.width, self.height) if d]
        return min(dims) if dims else None

    @property
    def filesize_mb(self) -> float | None:
        """Hajm megabaytlarda."""
        return round(self.filesize / 1_048_576, 1) if self.filesize else None


@dataclass(frozen=True, slots=True)
class MediaInfo:
    """Media haqidagi ma'lumot (yuklashdan oldin ko'rsatiladi)."""

    media_id: str
    title: str
    duration_s: int | None
    thumbnail: str | None
    uploader: str | None
    view_count: int | None
    is_live: bool
    formats: tuple[MediaFormat, ...] = field(default_factory=tuple)
    entries: int = 1
    uploader_id: str | None = None
    description: str | None = None

    @property
    def is_playlist(self) -> bool:
        """Bir nechta elementdan iboratmi (karusel yoki playlist)?"""
        return self.entries > 1


@dataclass(frozen=True, slots=True)
class DownloadedFile:
    """Diskka yuklab olingan fayl."""

    path: Path
    size: int
    ext: str
    title: str
    duration_s: int | None
    uploader: str | None = None
    uploader_id: str | None = None
    view_count: int | None = None
    thumbnail_url: str | None = None
    width: int | None = None
    height: int | None = None
    #: Manba thumbnail'i (jpg). Telegram `cover` sifatida yuboriladi.
    cover_path: Path | None = None
    #: Subtitle fayllari (.srt), har til uchun bittadan. `downloader.subtitles`
    #: o'chiq bo'lsa yoki manbada subtitle bo'lmasa — bo'sh.
    subtitle_paths: list[Path] = field(default_factory=list)
    #: Instagram posti: to'liq matn, layk va izohlar, mualliflar (collab'da
    #: bir nechta). Boshqa platformalarda bo'sh — caption ular uchun
    #: sarlavha bilan qoladi.
    description: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    authors: tuple[str, ...] = ()

    @property
    def is_audio(self) -> bool:
        """Fayl audiomi?"""
        return self.ext in ("mp3", "m4a", "opus", "ogg", "wav", "aac")

    @property
    def is_photo(self) -> bool:
        """Fayl rasmmi?

        Pinterest pinlarining ko'pi va Instagram postlarining bir qismi
        videosiz keladi — ular rasm sifatida yuboriladi.
        """
        return self.ext in ("jpg", "jpeg", "png", "webp")


#: Telegram'ning rasmiy Bot API'si yuklamani shu chegarada to'xtatadi (MB).
#: Lokal Bot API serveri (ADR-004) bu chegarani 2000 MB gacha ko'taradi.
OFFICIAL_UPLOAD_LIMIT_MB = 50


#: yt-dlp xatosidagi so'zlardan sababni aniqlash. Tartib muhim: "private
#: video" ham "sign in" ni eslatishi mumkin, shuning uchun aniqroq sabab
#: oldin tekshiriladi.
#: Instagram profil ma'lumoti — HD rasm manzili shu yerda.
_IG_PROFILE_API = "https://www.instagram.com/api/v1/users/web_profile_info/?username={}"
#: `web_profile_info` 429 bersa username -> pk. Cookie bilan ishlaydi.
_IG_SEARCH_API = "https://www.instagram.com/web/search/topsearch/?query={}"
#: Veb `users/info` — `hd_profile_pic_url_info` odatda 1080x1080.
#: `i.instagram.com` shu hostda kichik HTML ("We're sorry") qaytaradi.
_IG_USER_INFO_API = "https://www.instagram.com/api/v1/users/{}/info/"
#: Shu kenglikdan kichik rasm "HD" deb hisoblanmaydi — user-info so'raladi.
_IG_HD_MIN_WIDTH = 720
#: Instagram veb-ilovasining ochiq identifikatori — yt-dlp ham shuni yuboradi.
_IG_APP_ID = "936619743392459"
#: Instagram hodisalari (`ig:<hodisa>:<soat>`) qancha saqlanadi.
_IG_EVENT_TTL = 48 * 3600

_ERROR_SIGNS: tuple[tuple[tuple[str, ...], type[ExtractorError]], ...] = (
    (
        # Instagram anonim limiti. Xabarning oxirida "--cookies" maslahati
        # turadi, ya'ni bu qator "kirish kerak" dan OLDIN bo'lishi shart —
        # aks holda foydalanuvchiga kirish kerakligi aytilardi, holbuki
        # kutish yetadi. 2026-09-11 RAW: `web_profile_info` ~45 so'rovdan
        # keyin `Please wait a few minutes before you try again`.
        ("exceeded the rate-limit", "please wait a few minutes"),
        PlatformRateLimitError,
    ),
    (
        # Instagram bu matnni mavjud bo'lmagan post uchun ham, yopiq post
        # uchun ham beradi — xom javob ikkalasida `xig_polaris_media: null`.
        # Ichida "--cookies" bor, shu sabab ilgari "kirish kerak" chiqardi
        # (2026-09-11: `p/AAAAAAAAAAA`). "Topilmadi yoki yopiq" ikkalasini
        # ham to'g'ri aytadi.
        ("empty media response",),
        MediaNotFoundError,
    ),
    (
        # "not made this video available in your country" ham shu yerga
        # tushishi uchun naqsh qisqaroq olingan.
        ("available in your country", "geo restrict", "geo-restrict", "blocked it in"),
        GeoBlockedError,
    ),
    (
        # "isn't available to everyone" — Instagram yosh cheklovi. Jonli
        # bazada `Dc8q2AIAE9Q` 4 marta shu matn bilan umumiy xatoga tushgan;
        # xom javob: `"gating_type":3, "title":"Age-restricted content"`.
        (
            "sign in to confirm",
            "confirm your age",
            "age-restricted",
            "isn't available to everyone",
            "certain audiences",
            "you need to log in",
            "login required",
            "cookies",
        ),
        AuthRequiredError,
    ),
    (("too many requests", "rate limit", "http error 429"), PlatformRateLimitError),
    (
        # yt-dlp `max_filesize` dan oshgan faylni shunday rad etadi. Bu
        # naqsh bo'lmaganda xabar umumiy "havolani tekshiring" bo'lardi va
        # yonida hech qachon ishlamaydigan "qayta urinish" tugmasi chiqardi
        # — havola joyida edi, fayl shunchaki chegaradan katta.
        ("larger than max-filesize", "max-filesize"),
        MediaTooLargeError,
    ),
    (
        # "unavailable" alohida: YouTube "This video is unavailable" deydi va
        # "not available" bunga MOS KELMAYDI. Shu bir so'z farqi tufayli eng
        # ko'p uchraydigan xato umumiy `ExtractorError` ga tushardi: xabar
        # "havolani tekshiring" bo'lardi (havola joyida edi) va yonida
        # "qayta urinish" tugmasi chiqardi (hech qachon ishlamasdi).
        ("not available", "unavailable", "private", "removed", "deleted", "404"),
        MediaNotFoundError,
    ),
    (
        # Tarmoq eng OXIRIDA: bu naqshlar keng va yuqoridagi aniqroq
        # toifalarni yutib yuborishi mumkin. Bu yerga tushgan xato manbaga
        # umuman yetib bormagan degani — havolada aybi yo'q, shuning uchun
        # "havolani tekshiring" o'rniga "biroz o'tib urinib ko'ring" deyiladi.
        (
            "connection timed out",
            "curl: (28)",
            "curl: (35)",
            "tls connect error",
            "unable to download webpage",
            "connection reset",
            "name or service not known",
            "temporary failure in name resolution",
        ),
        NetworkUnreachableError,
    ),
)


class _YtdlpLog:
    """yt-dlp jurnali — faqat hajm chegarasi va eskirgan cookie satrlari ushlanadi.

    yt-dlp `max_filesize` dan oshgan faylni XATOSIZ tashlaydi: na fayl, na
    xato. Haqiqiy hajm faqat shu satrda bor: `File is larger than
    max-filesize (70963979 bytes > 52428800 bytes). Aborting.` Logger
    berilganda yt-dlp `quiet` dan qat'i nazar `to_screen` ni shu yerga
    yuboradi (`YoutubeDL.to_screen`). Qolgan satrlar tashlanadi — `quiet`
    ning ma'nosi saqlanadi.
    """

    _TOO_BIG = re.compile(r"larger than max-filesize \((\d+) bytes > (\d+) bytes\)")
    #: Burner sessiyasi o'lganda yt-dlp faqat shunday ogohlantiradi va jimgina
    #: anonim so'rovga o'tadi — cookie eskirgani boshqa hech qayerda ko'rinmaydi.
    _COOKIES_EXPIRED = "cookies are no longer valid"

    def __init__(self) -> None:
        self.too_big: tuple[int, int] | None = None
        self.cookies_expired = False

    def debug(self, message: str) -> None:
        if match := self._TOO_BIG.search(message):
            self.too_big = (int(match.group(1)), int(match.group(2)))
        if self._COOKIES_EXPIRED in message:
            self.cookies_expired = True

    info = warning = error = debug


def _classify(message: str, url: str, *, cookies_expired: bool = False) -> ExtractorError:
    """yt-dlp xabaridan sababni aniqlaydi.

    Sabab aniqlanmasa `ExtractorError` qoladi — u qayta urinishga ruxsat
    beradi, chunki tarmoq uzilishi ham shu yerga tushadi.

    `cookies_expired` xato bilan birga ketadi: burner sessiyasi o'lgani
    yt-dlp jurnalida qoladi, xato matnida esa yo'q.
    """
    lowered = message.lower()
    extra = {"cookies_expired": True} if cookies_expired else {}
    for tokens, error in _ERROR_SIGNS:
        if any(token in lowered for token in tokens):
            return error(message, url=url, **extra)
    return ExtractorError(message, url=url, **extra)


def _flags(info: dict[str, Any], log: _YtdlpLog) -> dict[str, Any]:
    """yt-dlp jurnalidan ushlangan belgilarni natijaga qo'shadi."""
    out = dict(info)
    if log.too_big:
        out["_too_big"] = log.too_big
    if log.cookies_expired:
        out["_cookies_expired"] = True
    return out


def _refusal_kind(exc: ExtractorError) -> str:
    """Anonim rad etish turi — hisoblagich nomi uchun."""
    if isinstance(exc, PlatformRateLimitError):
        return "rate_limit"
    if isinstance(exc, AuthRequiredError):
        return "auth"
    return "not_found"


@contextmanager
def _private_copy(source: Path, directory: Path) -> Iterator[Path]:
    """Cookie faylining shu ish uchun nusxasi (0600); ishdan keyin o'chiriladi.

    yt-dlp `cookiefile` ni ish oxirida QAYTA YOZADI (`YoutubeDL.close` ->
    `save_cookies`) va atomik emas — `open(fayl, 'w')`. Parallel ikki
    yuklash bitta faylni yozsa u buziladi va keyingi hamma burner so'rovi
    yiqiladi. Asl fayl faqat o'qiladi.
    """
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".cookies-", suffix=".txt", dir=directory)
    copy = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(source.read_bytes())
        yield copy
    finally:
        copy.unlink(missing_ok=True)


def _error_body(exc: Any) -> str:
    """HTTP xato javobining boshi — Instagram sababni JSON ichida yozadi."""
    try:
        return str(exc.response.read(500).decode("utf-8", "replace"))
    except Exception:  # javob allaqachon yopilgan bo'lishi mumkin
        return ""


def _https_pic(value: Any) -> str | None:
    """Faqat https rasm manzili — `file://` mahalliy faylni o'qitardi."""
    if isinstance(value, str) and urlparse(value).scheme == "https":
        return value
    return None


def _pic_choice(value: Any) -> tuple[int, str] | None:
    """`(kenglik, url)` — kenglik noma'lum bo'lsa 0."""
    url = _https_pic(value)
    if url is not None:
        return (0, url)
    if not isinstance(value, dict):
        return None
    url = _https_pic(value.get("url"))
    if url is None:
        return None
    width = value.get("width")
    return (width if isinstance(width, int) and width > 0 else 0, url)


def _avatar_url(user: Any) -> str | None:
    """Eng katta https profil rasmi. Manzil javobdan keladi."""
    if not isinstance(user, dict):
        return None
    best: tuple[int, str] | None = None
    for key in (
        "hd_profile_pic_url_info",
        "hd_profile_pic_versions",
        "profile_pic_url_hd",
        "profile_pic_url",
    ):
        value = user.get(key)
        items = value if isinstance(value, list) else (value,)
        for item in items:
            choice = _pic_choice(item)
            if choice is None:
                continue
            if best is None or choice[0] > best[0]:
                best = choice
    return best[1] if best else None


def _avatar_width(user: Any) -> int:
    """Ma'lum bo'lgan HD kenglik; yo'q bo'lsa 0."""
    if not isinstance(user, dict):
        return 0
    info = user.get("hd_profile_pic_url_info")
    if isinstance(info, dict) and isinstance(info.get("width"), int):
        width: int = info["width"]
        return max(0, width)
    versions = user.get("hd_profile_pic_versions")
    if not isinstance(versions, list):
        return 0
    widths = [
        item["width"]
        for item in versions
        if isinstance(item, dict) and isinstance(item.get("width"), int)
    ]
    return max(widths) if widths else 0


def _instagram_user_id(user: Any) -> str | None:
    """web_profile_info / users/info dagi raqamli id."""
    if not isinstance(user, dict):
        return None
    for key in ("id", "pk"):
        value = user.get(key)
        if isinstance(value, int) and value > 0:
            return str(value)
        if isinstance(value, str) and value.isdigit():
            return value
    return None


def _instagram_search_id(payload: Any, username: str) -> str | None:
    """topsearch natijasidan aniq username'ning pk'si."""
    if not isinstance(payload, dict):
        return None
    users = payload.get("users")
    if not isinstance(users, list):
        return None
    needle = username.casefold()
    for row in users:
        if not isinstance(row, dict):
            continue
        nested = row.get("user")
        user = nested if isinstance(nested, dict) else row
        handle = user.get("username")
        if isinstance(handle, str) and handle.casefold() == needle:
            return _instagram_user_id(user)
    return None


def _progress_hook(report: Callable[[float], None]) -> Callable[[dict[str, Any]], None]:
    """yt-dlp progress hook'ini foizga aylantiradi.

    `total_bytes` har doim ma'lum emas: jonli oqimda yoki noma'lum hajmda
    yt-dlp faqat taxmin beradi, ba'zan umuman bermaydi. Bunday holatda foiz
    hisoblanmaydi va indikator foizsiz ishlayveradi.
    """

    def hook(status: dict[str, Any]) -> None:
        if status.get("status") != "downloading":
            return
        total = status.get("total_bytes") or status.get("total_bytes_estimate")
        done = status.get("downloaded_bytes")
        if not total or not done:
            return
        report(min(100.0, done / total * 100))

    return hook


class Extractor:
    """yt-dlp bilan ishlaydi. Parametrlar sozlamalardan olinadi."""

    def __init__(
        self,
        settings: SettingsService,
        download_dir: Path,
        *,
        local_api: bool = False,
        redis: Redis | None = None,
    ) -> None:
        self._settings = settings
        self._download_dir = download_dir
        self._local_api = local_api
        # Instagram anonim/burner hodisalari uchun (`_count`). Bo'lmasa —
        # hisoblanmaydi, yuklash baribir ishlaydi.
        self._redis = redis

    async def sweep_temp_files(self) -> int:
        """Eskirgan vaqtinchalik fayllarni o'chiradi va sonini qaytaradi.

        Yuklash muvaffaqiyatli tugasa fayl darhol o'chiriladi. Ammo jarayon
        yuklash o'rtasida to'xtasa (crash, `systemctl restart`, OOM) yarim
        fayl `download_dir` da abadiy qoladi va disk asta to'ladi.

        Ishga tushishda chaqiriladi: systemd `Restart=always` bilan qayta
        ko'tarilgani uchun supurish crash'dan keyin o'z-o'zidan bajariladi.
        Yosh chegarasi `limits.temp_file_max_age_hours` dan olinadi — hozir
        yuklanayotgan faylni o'chirib yubormaslik uchun chegara kerak.
        """
        max_age_hours = await self._settings.get_int("limits.temp_file_max_age_hours")
        cutoff = time.time() - max_age_hours * 3600

        def _sweep() -> int:
            if not self._download_dir.exists():
                return 0
            removed = 0
            for path in self._download_dir.iterdir():
                if not path.is_file():
                    continue
                try:
                    if path.stat().st_mtime >= cutoff:
                        continue
                    path.unlink()
                except OSError as exc:  # boshqa jarayon o'chirgan yoki huquq yo'q
                    logger.warning("temp_file_delete_failed", file_name=path.name, error=str(exc))
                    continue
                removed += 1
            return removed

        removed = await asyncio.to_thread(_sweep)
        if removed:
            logger.info(
                "stale_temp_files_removed",
                removed_count=removed,
                max_age_hours=max_age_hours,
            )
        return removed

    async def _max_bytes(self) -> int:
        """Yuborish mumkin bo'lgan eng katta hajm (bayt).

        `limits.max_file_size_mb` sukut bo'yicha 2000 — bu lokal Bot API
        serverini nazarda tutadi. Server ulanmagan bo'lsa Telegram 50 MB da
        rad etadi, ya'ni fayl **yuklab bo'lingandan keyin** xato chiqadi.
        Shuning uchun chegara shu yerda kesiladi: bekorga yuklamaymiz.
        """
        max_mb = await self._settings.get_int("limits.max_file_size_mb")
        if not self._local_api:
            max_mb = min(max_mb, OFFICIAL_UPLOAD_LIMIT_MB)
        return max_mb * 1_048_576

    async def _ensure_disk_space(self) -> None:
        """Yuklashni boshlashdan oldin diskda joy borligini tekshiradi.

        yt-dlp video va audio oqimlarini alohida yuklab, keyin birlashtiradi —
        ya'ni tugagan faylning ikki barobariga yaqin joy vaqtincha band bo'ladi.
        Bir nechta parallel ish bilan bu diskni to'ldirib qo'yishi mumkin, disk
        to'lganda esa bot bilan birga MySQL ham yiqiladi. Ishni boshlanishidan
        oldin rad etish arzonroq.

        Raises:
            NoDiskSpaceError: bo'sh joy chegaradan kam.
        """
        min_free_mb = await self._settings.get_int("limits.min_free_disk_mb")
        if min_free_mb <= 0:
            return
        # Papka hali yaratilmagan bo'lishi mumkin (birinchi ishga tushish yoki
        # qo'lda o'chirilgan) — `disk_usage` unda FileNotFoundError beradi.
        probe = self._download_dir
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        usage = await asyncio.to_thread(shutil.disk_usage, probe)
        min_free = min_free_mb * 1_048_576
        if usage.free < min_free:
            logger.warning(
                "download_refused_disk_full",
                free_mb=usage.free // 1_048_576,
                min_free_mb=min_free_mb,
            )
            raise NoDiskSpaceError("diskda joy yetarli emas", free=usage.free, limit=min_free)

    # ------------------------------------------------------- parametr qurish

    async def build_options(
        self,
        *,
        platform: str,
        quality: str,
        outtmpl: str | None = None,
        for_probe: bool = False,
    ) -> dict[str, Any]:
        """yt-dlp uchun parametrlar lug'atini quradi.

        Bu funksiya tarmoqqa chiqmaydi — natijasi to'liq sinovdan o'tkaziladi.
        """
        options: dict[str, Any] = {
            "quiet": True,
            # `quiet` yt-dlp'ning o'z xabarlarini jimlatadi, lekin progress
            # chizig'ini emas — u alohida bayroq. Usiz har bir yuklash systemd
            # jurnaliga o'nlab "[download] 12.3% of ..." bo'lagini yozadi va
            # jurnal nosozlikni qidirish uchun yaroqsiz bo'lib qoladi.
            # Foydalanuvchiga ko'rinadigan indikator `progress_hooks` orqali
            # ishlaydi, shuning uchun bunga ta'sir qilmaydi.
            "noprogress": True,
            "no_warnings": True,
            "noplaylist": False,
            # Playlist chegarasi. `noplaylist: False` bo'lgani uchun yt-dlp
            # butun ro'yxatni yuklardi, yuborish esa `MAX_MEDIA_GROUP` (10)
            # da kesilardi — ya'ni 100 videolik playlistda 90 fayl diskka
            # yozilib, hech qayerga ketmasdi. `playlistend` uni manbadayoq
            # to'xtatadi. Karuselga ta'sir qilmaydi: Instagram posti
            # allaqachon 10 elementdan oshmaydi.
            "playlistend": await self._settings.get_int("downloader.playlist_max_items"),
            "socket_timeout": await self._settings.get_int("downloader.socket_timeout"),
            "retries": await self._settings.get_int("downloader.retries"),
            "format": QUALITY_FORMATS.get(quality, QUALITY_FORMATS["720p"]),
            # Yo'l shablonini validatsiyadan keyin quramiz — uni klass tanasida
            # yig'ish `FieldInfo` repr'ini yo'lga aylantirib yuborardi.
            "outtmpl": outtmpl or str(self._download_dir / "%(id)s.%(ext)s"),
        }

        # Audio sifati mp3 ga o'giriladi — manba kodeki ahamiyatsiz, saralash yo'q.
        if sort := QUALITY_SORT.get(quality if quality in QUALITY_FORMATS else "720p"):
            options["format_sort"] = list(sort)

        # Subtitle alohida `.srt` fayl bo'lib tushadi va video bilan birga
        # yuboriladi. `for_probe` da kerak emas: u faqat metama'lumot
        # o'qiydi va hech narsa yuklamaydi.
        if not for_probe and await self._settings.get_bool("downloader.subtitles"):
            langs = await self._settings.get_list("downloader.subtitle_langs")
            options |= {
                "writesubtitles": True,
                # YouTube'da qo'lda yozilgan subtitle ko'pincha yo'q, avtomatik
                # tanilgani esa bor — foydalanuvchi uchun farqi kam.
                "writeautomaticsub": True,
                "subtitleslangs": list(langs) or ["en"],
                "subtitlesformat": "srt",
            }

        if platform != "instagram" and (cookies := await self._cookie_file()):
            # `for_probe` da HAM kerak: YouTube "Sign in to confirm" ni
            # metama'lumot so'ralganda ham qaytaradi, ya'ni cookiesiz
            # sifat tanlash ekraniga umuman yetib bo'lmasdi.
            #
            # Instagram bundan mustasno: u avval anonim so'raladi, cookie
            # faqat rad etilganda qo'shiladi (`_anonymous_first`).
            options["cookiefile"] = str(cookies)

        if platform in IMPERSONATE_PLATFORMS and await self._settings.get_bool(
            "downloader.impersonate_required"
        ):
            # curl-cffi orqali brauzer TLS imzosini taqlid qilish. Usiz
            # Instagram va TikTok ekstraktorlari ishlamaydi.
            #
            # `for_probe` tekshiruvidan OLDIN turishi shart: probe har
            # havola uchun birinchi tarmoq so'rovi va TikTok uni
            # taqlidsiz TLS darajasida uzadi.
            #
            # Qiymat `ImpersonateTarget` bo'lishi SHART: yt-dlp uni
            # `is_supported_target` ichida `assert isinstance(...)` bilan
            # tekshiradi va satr berilsa `AssertionError` bilan yiqiladi.
            from yt_dlp.networking.impersonate import ImpersonateTarget

            options["impersonate"] = ImpersonateTarget.from_str(
                await self._settings.get_str("downloader.impersonate_target")
            )

        if platform == "instagram":
            # Rasm elementi yt-dlp'da format-siz keladi va u BIRINCHI rasmda
            # `No video formats found!` bilan butun karuselni to'xtatardi —
            # 2026-09-11 da 20 talik karuseldagi 13 video ham shu sabab
            # yetib bormadi. Bayroq bilan elementlar qaytadi, rasmlarni
            # `_image_item` o'zi oladi. Probe'da ham kerak: aks holda rasm
            # posti sifat tanlash ekranidayoq yiqilardi.
            options["ignore_no_formats_error"] = True

        if for_probe:
            options["skip_download"] = True
            return options

        options["max_filesize"] = await self._max_bytes()

        if quality == "audio":
            # Audio rejim faqat shu yerda yoqiladi. Uni standart
            # postprocessor sifatida qoldirish har bir video yuklashda
            # ovozni ajratib, videoni yo'q qilardi.
            audio_steps: list[dict[str, Any]] = [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
                {"key": "FFmpegMetadata"},
            ]
            # Muqova audioda ham kerak: Telegram pleerida va telefon musiqa
            # ro'yxatida ko'rinadi. Ilgari thumbnail faqat video shoxida
            # yuklanardi, ya'ni MP3 har doim muqovasiz ketardi.
            if await self._settings.get_bool("downloader.video_cover"):
                options["writethumbnail"] = True
                audio_steps.insert(
                    0,
                    {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                )
            options["postprocessors"] = audio_steps
        else:
            options["merge_output_format"] = "mp4"
            postprocessors: list[dict[str, Any]] = [{"key": "FFmpegMetadata"}]
            if await self._settings.get_bool("downloader.video_cover"):
                # Thumbnail'ni yt-dlp yuklaydi — ya'ni taqlid, sarlavhalar va
                # yo'naltirishlar video bilan bir xil yo'ldan o'tadi. Uni
                # o'zimiz `httpx` bilan olsak, Instagram va Facebook CDN'lari
                # so'rovni rad etardi.
                options["writethumbnail"] = True
                postprocessors.insert(
                    0,
                    {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
                )
            options["postprocessors"] = postprocessors

        return options

    # ------------------------------------------------------------- tarmoqqa

    async def probe(self, url: str, *, platform: str) -> MediaInfo:
        """Media haqida ma'lumot oladi (yuklamasdan).

        Raises:
            MediaNotFoundError: media mavjud emas yoki yopiq.
            ExtractorError: boshqa har qanday ajratish xatosi.
        """
        options = await self.build_options(platform=platform, quality="720p", for_probe=True)
        run = partial(self._extract_info, url, download=False)
        if platform == "instagram":
            raw = await self._anonymous_first(run, options, url=url)
        else:
            raw = await asyncio.to_thread(run, options)
        return self._to_media_info(raw)

    async def download(self, url: str, *, platform: str, quality: str) -> DownloadedFile:
        """Faylni diskka yuklab oladi.

        Raises:
            MediaTooLargeError: fayl ruxsat etilgan hajmdan katta.
            NoDiskSpaceError: diskda joy yetarli emas.
            MediaNotFoundError: media mavjud emas.
            ExtractorError: boshqa xatolik.
        """
        await self._ensure_disk_space()
        options = await self.build_options(platform=platform, quality=quality)
        raw = await asyncio.to_thread(self._extract_info, url, options, download=True)

        max_bytes = await self._max_bytes()
        path = self._resolve_path(raw)
        if path is None or not path.exists():
            # yt-dlp `max_filesize` dan oshgan faylni JIMGINA o'tkazib
            # yuboradi: xato ham bermaydi, fayl ham yozmaydi. Bu yerda uni
            # "fayl topilmadi" deb umumiy xatoga aylantirish foydalanuvchiga
            # "havolani tekshiring" va ishlamaydigan "qayta urinish" tugmasini
            # berardi — havola joyida, fayl esa shunchaki chegaradan katta.
            estimate = _known_size(raw)
            if estimate and estimate > max_bytes:
                raise MediaTooLargeError("fayl juda katta", size=estimate, limit=max_bytes, url=url)
            raise ExtractorError("yuklangan fayl topilmadi", url=url)

        size = path.stat().st_size
        if size > max_bytes:
            path.unlink(missing_ok=True)
            raise MediaTooLargeError("fayl juda katta", size=size, limit=max_bytes, url=url)

        return DownloadedFile(
            subtitle_paths=self._resolve_subtitles(raw),
            path=path,
            size=size,
            ext=path.suffix.lstrip("."),
            title=str(raw.get("title") or path.stem),
            duration_s=_as_int(raw.get("duration")),
            width=_as_int(raw.get("width")),
            height=_as_int(raw.get("height")),
            **_metadata_fields(raw),
        )

    async def download_all(
        self,
        url: str,
        *,
        platform: str,
        quality: str,
        on_progress: Callable[[float], None] | None = None,
    ) -> list[DownloadedFile]:
        """Media(lar)ni yuklaydi. Karusel/albom bo'lsa barcha elementlarni qaytaradi.

        Oddiy media uchun bitta elementli ro'yxat. Instagram karuseli uchun har
        element alohida fayl bo'ladi (raqobatchilar faqat birinchisini oladi).

        Raises:
            MediaTooLargeError: birorta fayl ruxsat etilgan hajmdan katta.
            NoDiskSpaceError: diskda joy yetarli emas.
            MediaNotFoundError: media mavjud emas.
            ExtractorError: boshqa xatolik.
        """
        await self._ensure_disk_space()
        if platform == "instagram" and (username := instagram_profile(url)):
            return [await self._download_avatar(username, url)]
        options = await self.build_options(platform=platform, quality=quality)
        if on_progress is not None:
            # Hook yt-dlp oqimidan, ya'ni boshqa thread'dan chaqiriladi.
            # Shuning uchun u faqat sonni yozadi va Telegram'ga hech narsa
            # yubormaydi — xabarni async tomondagi puls yangilaydi.
            options["progress_hooks"] = [_progress_hook(on_progress)]
        try:
            if platform == "instagram":
                raw = await self._anonymous_first(
                    partial(self._extract_instagram, url), options, url=url
                )
            else:
                raw = await asyncio.to_thread(self._extract_info, url, options, download=True)
        except ExtractorError as exc:
            # "No video formats found" — pin yoki post videosiz. Rasmni
            # olishga urinamiz: Pinterest'da rasm pinlari videodan ko'p.
            if "no video formats" not in str(exc).lower():
                raise
            return [await self._download_photo(url, platform=platform)]

        max_bytes = await self._max_bytes()
        results, skipped_big = await self._collect(raw, platform=platform, max_bytes=max_bytes)

        if not results:
            if skipped_big:
                raise MediaTooLargeError("barcha fayllar juda katta", limit=max_bytes, url=url)
            if too_big := raw.get("_too_big"):
                # DASH'da hajm oldindan noma'lum — faqat yt-dlp jurnalida bor.
                # Ilgari bu holat "yuklangan fayl topilmadi" bo'lardi: video
                # tashlanib faqat audio yozilgan va foydalanuvchiga "havolani
                # tekshiring" deyilgan (2026-09-11, 70.9 MB lik reel).
                raise MediaTooLargeError(
                    "fayl juda katta", size=too_big[0], limit=too_big[1], url=url
                )
            # yt-dlp `max_filesize` dan oshgan faylni JIMGINA o'tkazib
            # yuboradi: xato ham bermaydi, fayl ham yozmaydi. Uni "fayl
            # topilmadi" deb umumiy xatoga aylantirish foydalanuvchiga
            # "havolani tekshiring" va ishlamaydigan "qayta urinish"
            # tugmasini berardi — havola joyida, fayl chegaradan katta.
            estimate = _known_size(raw)
            if estimate and estimate > max_bytes:
                raise MediaTooLargeError("fayl juda katta", size=estimate, limit=max_bytes, url=url)
            raise ExtractorError("yuklangan fayl topilmadi", url=url)
        ready = [self._with_cover(await self._with_dimensions(item)) for item in results]
        return [await self._compatible(item) for item in ready]

    async def _download_photo(self, url: str, *, platform: str) -> DownloadedFile:
        """Videosiz postdan rasmni oladi.

        yt-dlp format topmasa ham metadata beradi, ichida original o'lchamli
        rasm manzili bo'ladi. Rasmni ham yt-dlp yozadi (`writethumbnail`),
        ya'ni taqlid va sarlavhalar boshqa yuklashlar bilan bir xil yo'ldan
        o'tadi — CDN'lar `httpx` so'rovini rad etardi.
        """
        options = await self.build_options(platform=platform, quality="720p", for_probe=True)
        options |= {
            "writethumbnail": True,
            "ignore_no_formats_error": True,
            "skip_download": True,
            "postprocessors": [
                {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"}
            ],
        }
        raw = await asyncio.to_thread(self._extract_info, url, options, download=True)

        images = sorted(self._download_dir.glob(f"{raw.get('id', '*')}*.jpg"))
        if not images:
            raise MediaNotFoundError("rasm topilmadi", url=url)

        image = images[0]
        size = image.stat().st_size
        if size > await self._max_bytes():
            raise MediaTooLargeError(
                "rasm juda katta", size=size, limit=await self._max_bytes(), url=url
            )

        return DownloadedFile(
            path=image,
            size=size,
            ext="jpg",
            title=str(raw.get("title") or image.stem),
            duration_s=None,
            width=_as_int(raw.get("width")),
            height=_as_int(raw.get("height")),
            **_metadata_fields(raw),
        )

    async def _collect(
        self, raw: dict[str, Any], *, platform: str, max_bytes: int
    ) -> tuple[list[DownloadedFile], bool]:
        """yt-dlp natijasidan elementlarni TARTIB bilan yig'adi.

        Qaytaradi: (elementlar, chegaradan oshgani tashlanganmi).

        Elementlar tartib bilan yuriladi: ilgari faqat fayli bor elementlar
        yig'ilib, metama'lumot indeks bo'yicha olinardi — orada rasm bo'lsa
        keyingi videoga boshqa elementning sarlavhasi tushardi.
        """
        results: list[DownloadedFile] = []
        skipped_big = False
        for entry in self._entry_meta(raw):
            merged = raw if entry is raw else {**raw, **entry}
            if platform == "instagram" and not entry.get("formats"):
                # Rasm — `formats` YO'Qligi bilan aniqlanadi va fayl yo'lidan
                # OLDIN tekshiriladi. Teskari tartibda yt-dlp yozgan
                # thumbnail (`<id>.jpg`, 720x900) "video" deb olinardi —
                # 2026-09-11 da `C55V-0Bt8WW` 1080x1350 o'rniga shuni berdi.
                if image := await self._image_item(merged, max_bytes):
                    results.append(image)
                continue

            path = self._resolve_path(entry)
            if path is None or not await asyncio.to_thread(path.exists):
                # Formatli, lekin faylsiz — max-filesize tashlagan video.
                # Uni thumbnail'i bilan "rasm" qilib yuborish xato bo'lardi.
                continue
            size = (await asyncio.to_thread(path.stat)).st_size
            if size > max_bytes:
                # Bir element juda katta bo'lsa — o'shani tashlaymiz, qolganini
                # yuboramiz. Butun karusel yiqilmasligi kerak.
                await asyncio.to_thread(path.unlink, True)
                skipped_big = True
                continue
            results.append(
                DownloadedFile(
                    subtitle_paths=self._resolve_subtitles(merged),
                    path=path,
                    size=size,
                    ext=path.suffix.lstrip("."),
                    title=str(entry.get("title") or raw.get("title") or path.stem),
                    duration_s=_as_int(entry.get("duration") or raw.get("duration")),
                    width=_as_int(entry.get("width") or raw.get("width")),
                    height=_as_int(entry.get("height") or raw.get("height")),
                    **_metadata_fields(merged),
                    **(_post_fields(merged) if platform == "instagram" else {}),
                )
            )
        return results, skipped_big

    async def _image_item(self, entry: dict[str, Any], max_bytes: int) -> DownloadedFile | None:
        """Instagram rasm elementini ASL o'lchamda olib, JPEG qiladi.

        Yiqilsa `None` — karuselning qolgan elementlari baribir yuboriladi.
        """
        url = _image_url(entry)
        if url is None:
            return None
        if urlparse(url).scheme != "https":
            # Manzil Instagram javobidan keladi, ya'ni ishonchsiz.
            logger.warning("image_url_not_https_skipped", url_item=url[:80])
            return None

        stem = re.sub(r"[^A-Za-z0-9_-]", "_", str(entry.get("id") or "rasm"))[:64]
        try:
            target = await self._jpeg_from(url, stem, max_bytes)
        except (ExtractorError, MediaToolError) as exc:
            logger.warning("instagram_image_failed", error=str(exc))
            return None

        size = (await asyncio.to_thread(target.stat)).st_size
        if size > max_bytes:
            await asyncio.to_thread(target.unlink, True)
            return None
        dims = await probe_dimensions(target)
        return DownloadedFile(
            path=target,
            size=size,
            ext="jpg",
            title=str(entry.get("title") or target.stem),
            duration_s=None,
            width=dims[0] if dims else None,
            height=dims[1] if dims else None,
            **_metadata_fields(entry),
            **_post_fields(entry),
        )

    async def _download_avatar(self, username: str, url: str) -> DownloadedFile:
        """Instagram profil rasmi, HD (2026-09-11, 14-qaror).

        `web_profile_info` — Instagram eng qattiq cheklaydigan endpoint
        (2026-09-11 RAW: ~45 anonim so'rovdan keyin 401 "Please wait a few
        minutes"; cookie bilan ham IP WAF 429). Anonim rad etilsa burner
        `topsearch` + veb `users/info` (www, i. emas).
        """
        options = await self.build_options(platform="instagram", quality="720p", for_probe=True)
        options["http_headers"] = {
            "X-IG-App-ID": _IG_APP_ID,
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.instagram.com/",
            "Accept": "*/*",
        }
        user = await self._ig_avatar_user(username, options, url=url)
        user = await self._hd_avatar_user(user, options, url=url)
        picture = _avatar_url(user)
        if picture is None:
            raise MediaNotFoundError("profil topilmadi", url=url)

        stem = "avatar_" + re.sub(r"[^A-Za-z0-9_-]", "_", username)
        try:
            target = await self._jpeg_from(picture, stem, await self._max_bytes())
        except MediaToolError as exc:
            raise ExtractorError(f"profil rasmi o'girilmadi: {exc}", url=url) from exc
        size = (await asyncio.to_thread(target.stat)).st_size
        dims = await probe_dimensions(target)
        full_name = user.get("full_name") if isinstance(user, dict) else None
        return DownloadedFile(
            path=target,
            size=size,
            ext="jpg",
            title=f"@{username}",
            duration_s=None,
            width=dims[0] if dims else None,
            height=dims[1] if dims else None,
            uploader=full_name if isinstance(full_name, str) and full_name else None,
            authors=(username,),
        )

    async def _ig_avatar_user(self, username: str, options: dict[str, Any], *, url: str) -> Any:
        """Avval `web_profile_info`; 429/401 bo'lsa topsearch + users/info."""
        try:
            payload = await asyncio.to_thread(
                self._fetch_json, _IG_PROFILE_API.format(username), options
            )
        except (AuthRequiredError, PlatformRateLimitError) as refused:
            await self._count(f"anon_{_refusal_kind(refused)}")
            try:
                found = await self._ig_user_via_search(username, options, url=url)
            except MediaNotFoundError:
                # Qidiruv bo'sh — profil yo'qligi emas, asl 429/401.
                raise refused from None
            if found is not None:
                return found
            raise
        data = payload.get("data")
        user = data.get("user") if isinstance(data, dict) else None
        if isinstance(user, dict):
            return user
        raise MediaNotFoundError("profil topilmadi", url=url)

    async def _ig_user_via_search(
        self, username: str, options: dict[str, Any], *, url: str
    ) -> dict[str, Any] | None:
        """Cookie bilan username -> pk -> HD `users/info`. Cookie yo'q bo'lsa None."""
        source = await self._cookie_file()
        if source is None:
            return None
        query = quote(username, safe="._")
        with _private_copy(source, self._download_dir) as jar:
            cookie_opts = {**options, "cookiefile": str(jar)}
            try:
                search = await asyncio.to_thread(
                    self._fetch_json, _IG_SEARCH_API.format(query), cookie_opts
                )
                user_id = _instagram_search_id(search, username)
                if user_id is None:
                    raise MediaNotFoundError("profil topilmadi", url=url)
                extra = await asyncio.to_thread(
                    self._fetch_json, _IG_USER_INFO_API.format(user_id), cookie_opts
                )
            except MediaNotFoundError:
                raise
            except ExtractorError:
                await self._count("burner_refused")
                raise
        extra_user = extra.get("user")
        if not isinstance(extra_user, dict):
            await self._count("burner_refused")
            raise ExtractorError("javob user emas", url=url)
        handle = extra_user.get("username")
        if isinstance(handle, str) and handle.casefold() != username.casefold():
            raise MediaNotFoundError("profil topilmadi", url=url)
        await self._count("burner_ok")
        return extra_user

    async def _hd_avatar_user(self, user: Any, options: dict[str, Any], *, url: str) -> Any:
        """web_profile_info 320px bersa, `users/info` dan 1080 px so'raydi.

        Qo'shimcha so'rov yiqilsa asl foydalanuvchi qoladi — kichik rasm
        yo'q rasmdan yaxshiroq.
        """
        if not isinstance(user, dict) or _avatar_width(user) >= _IG_HD_MIN_WIDTH:
            return user
        user_id = _instagram_user_id(user)
        if user_id is None:
            return user
        try:
            extra = await self._anonymous_first(
                partial(self._fetch_json, _IG_USER_INFO_API.format(user_id)),
                options,
                url=url,
            )
        except ExtractorError:
            return user
        extra_user = extra.get("user")
        if isinstance(extra_user, dict) and _avatar_url(extra_user):
            return extra_user
        return user

    async def _jpeg_from(self, url: str, stem: str, max_bytes: int) -> Path:
        """Rasmni asl o'lchamda olib JPEG qiladi; manba fayl har holda o'chiriladi.

        CDN'ga cookie yuborilmaydi: manzil imzolangan, burner kerak emas.
        """
        source = self._download_dir / f"{stem}.photo.src"
        target = self._download_dir / f"{stem}.photo.jpg"
        options = await self.build_options(platform="instagram", quality="720p", for_probe=True)
        try:
            await asyncio.to_thread(self._http_get, url, options, source, max_bytes)
            await to_jpeg(source, target)
        finally:
            await asyncio.to_thread(source.unlink, True)
        return target

    @staticmethod
    def _fetch_json(url: str, options: dict[str, Any]) -> dict[str, Any]:
        """JSON so'rov yt-dlp HTTP qatlami bilan — taqlid, cookie, sarlavhalar bir xil.

        HTTP holati xato turiga aylanadi: 404 — topilmadi, 429 yoki "please
        wait" — limit, 401/403 — kirish kerak. Oxirgi uchtasi
        `_anonymous_first` ni burner'ga o'tkazadi.
        """
        from yt_dlp import YoutubeDL
        from yt_dlp.networking.exceptions import HTTPError

        try:
            with YoutubeDL(options) as ydl, ydl.urlopen(url) as response:
                body = response.read()
        except HTTPError as exc:
            text = _error_body(exc)
            detail = f"HTTP {exc.status}: {text}"
            if exc.status == 404:
                raise MediaNotFoundError(detail, url=url) from exc
            if exc.status == 429 or "please wait" in text.lower():
                raise PlatformRateLimitError(detail, url=url) from exc
            if exc.status in (401, 403):
                raise AuthRequiredError(detail, url=url) from exc
            raise ExtractorError(detail, url=url) from exc
        except Exception as exc:  # yt-dlp tarmoq xatolari turli sinfda
            raise ExtractorError(f"so'rov yiqildi: {exc}", url=url) from exc
        try:
            payload = json.loads(body)
        except ValueError as exc:
            raise ExtractorError("javob JSON emas", url=url) from exc
        if not isinstance(payload, dict):
            raise ExtractorError("javob JSON obyekt emas", url=url)
        return payload

    @staticmethod
    def _http_get(url: str, options: dict[str, Any], target: Path, max_bytes: int) -> None:
        """URL'ni yt-dlp'ning HTTP qatlami bilan diskka yozadi.

        yt-dlp'niki olinadi, `httpx` emas: impersonation va sarlavhalar
        boshqa so'rovlar bilan bir xil bo'ladi, `file://` esa sukut bo'yicha
        rad etiladi (`enable_file_urls` o'chiq).
        """
        from yt_dlp import YoutubeDL

        try:
            with YoutubeDL(options) as ydl, ydl.urlopen(url) as response:
                data = response.read(max_bytes + 1)
        except Exception as exc:  # yt-dlp tarmoq xatolari turli sinfda
            raise ExtractorError(f"rasm yuklanmadi: {exc}", url=url) from exc
        if len(data) > max_bytes:
            raise MediaTooLargeError("rasm juda katta", size=len(data), limit=max_bytes, url=url)
        try:
            # Papka SHART: faqat rasmli postda uni hech narsa yaratmaydi —
            # karuselda birinchi video yaratardi va nuqson yashirinib qolardi.
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        except OSError as exc:
            raise ExtractorError(f"rasm diskka yozilmadi: {exc}", url=url) from exc

    async def _compatible(self, item: DownloadedFile) -> DownloadedFile:
        """Telegram o'ynamaydigan kodekni moslashtiradi (VP9/AV1 -> H.264, Opus -> AAC).

        Moslash yiqilsa yoki natija chegaradan oshsa ASL fayl yuboriladi:
        iPhone'da xira bo'lsa ham Android va kompyuterda o'ynaydi, ya'ni
        yuklashni butunlay yo'qotishdan yaxshi. H.264 ~40% kattaroq, shuning
        uchun 2 GB ga yaqin VP9 moslangandan keyin sig'masligi mumkin.
        """
        if item.is_audio or item.is_photo:
            return item
        if not await self._settings.get_bool("downloader.h264_compat"):
            return item

        target = item.path.with_name(f"{item.path.stem}-h264.mp4")
        try:
            converted = await make_compatible(
                item.path,
                target,
                preset=await self._settings.get_str("downloader.h264_preset"),
                crf=await self._settings.get_int("downloader.h264_crf"),
            )
        except MediaToolError as exc:
            logger.warning("codec_conversion_failed_sending_original", error=str(exc))
            return item
        if converted is None:
            return item

        size = (await asyncio.to_thread(converted.stat)).st_size
        if size > await self._max_bytes():
            logger.warning("converted_file_too_large_sending_original", size_bytes=size)
            await asyncio.to_thread(converted.unlink, True)
            return item
        await asyncio.to_thread(item.path.unlink, True)
        return replace(item, path=converted, size=size, ext="mp4")

    @staticmethod
    def _with_cover(item: DownloadedFile) -> DownloadedFile:
        """Yonida turgan thumbnail faylini topib biriktiradi.

        yt-dlp uni `<id>.jpg` nomi bilan fayl yoniga yozadi. Topilmasa
        (sozlama o'chiq, manbada thumbnail yo'q, konvertatsiya yiqildi) —
        muqovasiz davom etamiz, bu xato emas.

        Audio ham shu yerdan o'tadi: MP3 muqovasi Telegram pleerida va
        telefonning musiqa ro'yxatida ko'rinadi. Ilgari audio bu yerda
        ataylab chetlab o'tilardi.
        """
        cover = item.path.with_suffix(".jpg")
        if cover == item.path or not cover.exists():
            return item
        return replace(item, cover_path=cover)

    @staticmethod
    async def _with_dimensions(item: DownloadedFile) -> DownloadedFile:
        """O'lchamlar yetishmasa faylning o'zidan o'qiydi.

        Metadata to'liq bo'lsa hech narsa qilinmaydi — odatiy yo'lda
        qo'shimcha jarayon ishga tushmaydi.
        """
        if item.is_audio or (item.width and item.height):
            return item
        size = await probe_dimensions(item.path)
        if size is None:
            return item
        return replace(item, width=size[0], height=size[1])

    # ------------------------------------------------------------------ ichki

    @staticmethod
    def _extract_instagram(url: str, options: dict[str, Any]) -> dict[str, Any]:
        """Instagram: avval metama'lumot, so'ng FAQAT video elementlar yuklanadi.

        `ignore_no_formats_error` faqat extraction'ni yumshatadi. Yuklash
        rejimida yt-dlp rasm elementiga ham format tanlaydi va
        `Requested format is not available` bilan butun karuselni to'xtatadi
        — 2026-09-11 da jonli `DJ1Cd3voHl0` da ko'rildi.

        Instagram API'ga baribir BITTA so'rov: ikkinchi bosqich allaqachon
        olingan ma'lumotdan ishlaydi (yt-dlp'ning `--load-info-json` yo'li),
        faqat CDN'dan fayllar tortiladi. Birinchi bosqich thumbnail ham
        yozmaydi — rasmlarni `_image_item` asl o'lchamda oladi.
        """
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError, UnsupportedError

        log = _YtdlpLog()
        options = {**options, "logger": log}
        try:
            with YoutubeDL(options) as ydl:
                for patched in _instagram_ies():
                    ydl.add_info_extractor(patched())
                info = ydl.extract_info(url, download=False)
                if info is None:
                    raise MediaNotFoundError("ma'lumot olinmadi", url=url)
                entries = info.get("entries")
                if isinstance(entries, list):
                    videos = [e for e in entries if isinstance(e, dict) and e.get("formats")]
                    if videos:
                        done = ydl.process_ie_result({**info, "entries": videos}, download=True)
                        by_id = {
                            e.get("id"): e
                            for e in (done or {}).get("entries") or []
                            if isinstance(e, dict)
                        }
                        info["entries"] = [
                            by_id.get(e.get("id"), e) if isinstance(e, dict) else e for e in entries
                        ]
                elif info.get("formats"):
                    info = ydl.process_ie_result(info, download=True)
        except UnsupportedError as exc:
            raise MediaNotFoundError(str(exc), url=url) from exc
        except DownloadError as exc:
            raise _classify(str(exc), url, cookies_expired=log.cookies_expired) from exc
        except ExtractorError:
            raise
        except Exception as exc:  # yt-dlp turli xil xatoliklar chiqaradi
            logger.exception("ytdlp_unexpected_error", url=url)
            raise ExtractorError(str(exc), url=url) from exc
        return _flags(info, log)

    @staticmethod
    def _extract_info(url: str, options: dict[str, Any], *, download: bool) -> dict[str, Any]:
        """yt-dlp ni sinxron chaqiradi (alohida oqimda bajariladi)."""
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError, UnsupportedError

        log = _YtdlpLog()
        options = {**options, "logger": log}
        try:
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=download)
        except UnsupportedError as exc:
            raise MediaNotFoundError(str(exc), url=url) from exc
        except DownloadError as exc:
            raise _classify(str(exc), url, cookies_expired=log.cookies_expired) from exc
        except Exception as exc:  # yt-dlp turli xil xatoliklar chiqaradi
            logger.exception("ytdlp_unexpected_error", url=url)
            raise ExtractorError(str(exc), url=url) from exc

        if info is None:
            raise MediaNotFoundError("ma'lumot olinmadi", url=url)
        return _flags(info, log)

    @staticmethod
    def _resolve_path(raw: dict[str, Any]) -> Path | None:
        """yt-dlp javobidan yakuniy fayl yo'lini topadi."""
        downloads = raw.get("requested_downloads")
        if isinstance(downloads, list) and downloads:
            first = downloads[0]
            if isinstance(first, dict) and (name := first.get("filepath")):
                return Path(str(name))
        if name := raw.get("filename"):
            return Path(str(name))
        if name := raw.get("_filename"):
            return Path(str(name))
        return None

    async def _cookie_file(self) -> Path | None:
        """Sozlangan cookie fayli — faqat u haqiqatan mavjud bo'lsa.

        Mavjud bo'lmagan yo'l yt-dlp'ni `ERROR: [Errno 2]` bilan uzadi va
        BARCHA yuklash yiqiladi: bitta noto'g'ri yozilgan yo'l butun botni
        o'chirib qo'yardi. Shuning uchun yo'q fayl jimgina o'tkazib
        yuboriladi — ogohlantirish bilan.
        """
        raw = (await self._settings.get_str("downloader.cookies_file")).strip()
        if not raw:
            return None
        path = Path(raw)
        if not await asyncio.to_thread(path.is_file):
            logger.warning("cookie_file_missing", path=path)
            return None
        return path

    async def _anonymous_first(
        self,
        run: Callable[[dict[str, Any]], dict[str, Any]],
        options: dict[str, Any],
        *,
        url: str,
    ) -> dict[str, Any]:
        """Instagram: avval anonim, rad etilsa burner cookie bilan (2026-09-11, 17-qaror).

        Burner bitta: u bloklansa story, yosh cheklovi va limit ortidagi hamma
        narsa yopiladi. Shuning uchun u faqat anonim so'rov rad etilganda
        ishlatiladi — kirish kerak, limit yoki bo'sh javob.

        Har natija hisoblanadi (`ig:*` Redis kalitlari): `deploy/health.sh`
        burner rad etilsa yoki cookie eskirsa ogohlantiradi.
        """
        try:
            return await asyncio.to_thread(run, options)
        except (AuthRequiredError, PlatformRateLimitError, MediaNotFoundError) as refused:
            await self._count(f"anon_{_refusal_kind(refused)}")
            source = await self._cookie_file()
            if source is None:
                logger.warning(
                    "instagram_anonymous_refused_no_cookie",
                    message_key=refused.message_key,
                    url=url,
                )
                raise
            logger.info(
                "instagram_anonymous_refused_using_burner",
                message_key=refused.message_key,
                url=url,
            )

        with _private_copy(source, self._download_dir) as jar:
            try:
                raw = await asyncio.to_thread(run, {**options, "cookiefile": str(jar)})
            except ExtractorError as exc:
                expired = bool(exc.context.get("cookies_expired"))
                await self._count("cookie_expired" if expired else "burner_refused")
                logger.warning("instagram_burner_refused", message_key=exc.message_key, url=url)
                raise
        await self._count("cookie_expired" if raw.get("_cookies_expired") else "burner_ok")
        return raw

    async def _count(self, event: str) -> None:
        """Instagram hodisasini soatlik hisoblagichga qo'shadi (48 soat saqlanadi)."""
        if self._redis is None:
            return
        key = f"ig:{event}:{datetime.now(UTC):%Y%m%d%H}"
        try:
            await self._redis.incr(key)
            await self._redis.expire(key, _IG_EVENT_TTL)
        except RedisError as exc:
            logger.debug("instagram_counter_write_failed", error=str(exc))

    @staticmethod
    def _resolve_subtitles(raw: dict[str, Any]) -> list[Path]:
        """Yuklangan subtitle fayllarini topadi.

        yt-dlp ularni `requested_subtitles` da qaytaradi — har til uchun
        bitta yozuv. Fayl diskda yo'q bo'lishi mumkin: manbada o'sha til
        yo'q bo'lsa yt-dlp jimgina o'tkazib yuboradi, xato bermaydi.
        """
        requested = raw.get("requested_subtitles")
        if not isinstance(requested, dict):
            return []
        found: list[Path] = []
        for entry in requested.values():
            if not isinstance(entry, dict):
                continue
            if name := entry.get("filepath"):
                path = Path(str(name))
                if path.exists():
                    found.append(path)
        return found

    @staticmethod
    def _entry_meta(raw: dict[str, Any]) -> list[dict[str, Any]]:
        """Har element uchun metama'lumot (karusel bo'lsa ro'yxat)."""
        entries = raw.get("entries")
        if isinstance(entries, list) and entries:
            return [e if isinstance(e, dict) else {} for e in entries]
        return [raw]

    @staticmethod
    def _to_media_info(raw: dict[str, Any]) -> MediaInfo:
        """yt-dlp javobini domen obyektiga aylantiradi."""
        entries = raw.get("entries")
        entry_count = len(entries) if isinstance(entries, list) else 1

        formats: list[MediaFormat] = []
        for item in raw.get("formats") or []:
            if not isinstance(item, dict):
                continue
            height = _as_int(item.get("height"))
            width = _as_int(item.get("width"))
            fmt = MediaFormat(
                format_id=str(item.get("format_id", "")),
                quality="audio",
                ext=str(item.get("ext", "")),
                filesize=_as_int(item.get("filesize") or item.get("filesize_approx")),
                height=height,
                is_audio_only=item.get("vcodec") in (None, "none"),
                width=width,
                vcodec=str(item.get("vcodec") or "") or None,
                acodec=str(item.get("acodec") or "") or None,
            )
            formats.append(replace(fmt, quality=f"{fmt.res}p") if fmt.res else fmt)

        return MediaInfo(
            media_id=str(raw.get("id", "")),
            title=str(raw.get("title") or "media"),
            duration_s=_as_int(raw.get("duration")),
            thumbnail=raw.get("thumbnail"),
            uploader=raw.get("uploader") or raw.get("channel"),
            view_count=_as_int(raw.get("view_count")),
            is_live=bool(raw.get("is_live")),
            formats=tuple(formats),
            entries=entry_count,
            uploader_id=_channel_handle(raw),
            description=raw.get("description"),
        )


def _channel_handle(raw: dict[str, Any]) -> str | None:
    """Kanal identifikatorini (@username yoki channel_id) qaytaradi."""
    for key in ("uploader_id", "channel_id"):
        value = raw.get(key)
        if value:
            return str(value)
    return None


def _metadata_fields(raw: dict[str, Any]) -> dict[str, Any]:
    """DownloadedFile uchun metadata maydonlari."""
    thumbnail = raw.get("thumbnail")
    return {
        "uploader": raw.get("uploader") or raw.get("channel"),
        "uploader_id": _channel_handle(raw),
        "view_count": _as_int(raw.get("view_count")),
        "thumbnail_url": str(thumbnail) if thumbnail else None,
    }


def _post_fields(raw: dict[str, Any]) -> dict[str, Any]:
    """Instagram posti caption'i uchun: matn, layk, izoh, mualliflar.

    Faqat Instagram uchun chaqiriladi (2026-09-11 qarori, 6-8-savollar).
    YouTube ham `description` va `like_count` beradi, lekin u yerda tavsif
    havola va reklamaga to'la — caption sarlavha bilan qoladi.
    """
    description = raw.get("description")
    authors = raw.get("post_authors")
    return {
        "description": description if isinstance(description, str) else None,
        "like_count": _as_int(raw.get("like_count")),
        "comment_count": _as_int(raw.get("comment_count")),
        "authors": tuple(authors) if isinstance(authors, list) else (),
    }


def _post_authors(product: dict[str, Any]) -> list[str]:
    """Post mualliflari: asosiy muallif, keyin hammualliflar — takrorsiz."""
    user = product.get("user")
    names = [user.get("username") if isinstance(user, dict) else None]
    names += [
        p.get("username") for p in product.get("coauthor_producers") or () if isinstance(p, dict)
    ]
    return list(dict.fromkeys(n for n in names if isinstance(n, str) and n))


@cache
def _instagram_ies() -> tuple[type[Any], ...]:
    """yt-dlp'ning Instagram post va story ekstraktorlari + mualliflar, yashirilgan layklar.

    yt-dlp `coauthor_producers` ni o'qimaydi — collab postda faqat asosiy
    muallif qolardi. Javobning o'zida hammasi bor (2026-09-11 RAW,
    `Db3A9Woi3Vu`: `user` = collabwithcreator.in, `coauthor_producers` =
    apeitnow.official), ya'ni qo'shimcha so'rov kerak emas. Story ham shu
    yo'ldan o'tadi: "Video by ..." sarlavhasi o'rniga `@muallif` chiqadi.

    `ie_key` o'zgarmaydi: `add_info_extractor` shu kalit bo'yicha yt-dlp'ning
    o'z ekstraktorini JOYIDA almashtiradi, ro'yxat oxiriga qo'shmaydi.
    """
    from yt_dlp.extractor.instagram import InstagramIE, InstagramStoryIE

    def patched(base: Any) -> type[Any]:
        class _Patched(base):  # type: ignore[misc]  # shortcut: yt_dlp ships no stubs, subclassing its Any base; remove when yt_dlp is typed
            IE_NAME = base.IE_NAME

            @classmethod
            def ie_key(cls) -> str:
                return str(base.ie_key())

            def _extract_product(
                self, product_info: Any, video_id: str | None = None, get_comments: bool = True
            ) -> Any:
                info = super()._extract_product(product_info, video_id, get_comments)
                product = product_info[0] if isinstance(product_info, list) else product_info
                if not isinstance(info, dict) or not isinstance(product, dict):
                    return info
                extra: dict[str, Any] = {"post_authors": _post_authors(product)}
                if product.get("like_and_view_counts_disabled"):
                    # Muallif hisoblagichlarni yashirgan — biz ham ko'rsatmaymiz.
                    extra |= {"like_count": None, "view_count": None}
                for target in (info, *(info.get("entries") or ())):
                    if isinstance(target, dict):
                        target.update(extra)
                return info

        return _Patched

    return (patched(InstagramIE), patched(InstagramStoryIE))


def _as_int(value: Any) -> int | None:
    """Qiymatni butun songa aylantiradi; imkonsiz bo'lsa `None`."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def available_impersonate_targets() -> int:
    """Mavjud impersonate target'lar soni.

    Nolga teng bo'lsa `curl-cffi` o'rnatilmagan va Instagram ishlamaydi.

    Ishlab chiqarish oqimi buni chaqirmaydi — u faqat diagnostika:
    `smoke` testlari muhitni tekshirish uchun ishlatadi.
    `docs/10-operations/README.md` esa xuddi shu tekshiruvni yt-dlp'ni
    to'g'ridan-to'g'ri chaqirib bajaradi, ya'ni operator uchun venv shart
    emas.
    """

    def _count() -> int:
        try:
            from yt_dlp import YoutubeDL

            with YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
                return len(ydl._get_available_impersonate_targets())
        except Exception:
            return 0

    return await asyncio.to_thread(_count)


def _known_size(raw: dict[str, Any]) -> int | None:
    """yt-dlp bergan ma'lumotdan fayl hajmini taxmin qiladi.

    Yuklash o'tkazib yuborilganda ham format ma'lumoti qoladi, ya'ni
    "qancha katta edi" degan savolga javob bor.
    """
    candidates: list[Any] = list(raw.get("requested_downloads") or [])
    candidates.append(raw)
    candidates.extend(raw.get("requested_formats") or [])
    sizes = [
        int(value)
        for item in candidates
        if isinstance(item, dict)
        for key in ("filesize", "filesize_approx")
        if (value := item.get(key))
    ]
    return max(sizes) if sizes else None


def available_qualities(info: MediaInfo, offered: list[str]) -> list[str]:
    """Manbada haqiqatan mavjud sifatlarni qaytaradi.

    `offered` reyestrdan keladi va barcha sifatlarni sanaydi, lekin manba
    ularning hammasini bermasligi mumkin: 240p video uchun 360p/480p/720p/1080p
    tugmalari bir xil faylni beradi, ya'ni tanlov soxta bo'ladi.

    Format ma'lumoti umuman bo'lmasa (Instagram karuseli, Facebook) bo'sh
    ro'yxat qaytariladi — chaqiruvchi bundan "tanlov yo'q" degan xulosa
    chiqaradi.
    """
    heights = [f.res for f in info.formats if not f.is_audio_only and f.res]
    if not heights:
        return []

    tallest = max(heights)
    result: list[str] = []
    for quality in offered:
        if quality == "audio":
            result.append(quality)
            continue
        try:
            height = int(quality.rstrip("p"))
        except ValueError:
            continue
        if height <= tallest:
            result.append(quality)

    # Manba eng past taklifdan ham pastroq bo'lsa (masalan 240p), hech qanday
    # video varianti qolmaydi — eng kichigini beramiz, aks holda faqat audio.
    if not any(q != "audio" for q in result):
        smallest = min(
            (q for q in offered if q != "audio"),
            key=lambda q: int(q.rstrip("p")),
            default=None,
        )
        if smallest:
            result.insert(0, smallest)
    return result


def estimate_quality_sizes(info: MediaInfo, offered: list[str]) -> dict[str, str]:
    """Har bir taklif qilingan sifat uchun taxminiy hajmni matn ko'rinishida qaytaradi.

    Hajm `QUALITY_FORMATS` dagi `bestvideo[height<=N]+bestaudio` selektori
    aslida qaysi formatni oladi — o'shanga qarab hisoblanadi. yt-dlp formatlarni
    yomondan yaxshiga qarab tartiblaydi va `best*` **oxirgi mos** formatni
    tanlaydi, eng kattasini emas. Ilgari bu yerda `max(filesize)` ishlatilardi
    va u H.264 nusxasini olardi, holbuki yt-dlp samaraliroq VP9/AV1 ni yuklaydi
    — natijada 1080p uchun 80.5 MB ko'rsatilib, haqiqatda 32.3 MB tushardi.

    2026-09-11 dan saralash H.264 va AAC ni afzal ko'radi (`QUALITY_SORT`) —
    ya'ni YouTube'da hajm VP9/AV1 emas, H.264 nusxasi bo'yicha hisoblanadi:
    kattaroq, lekin iPhone'da o'ynaydigani shu.

    Hajmi noma'lum sifatlar natijaga kiritilmaydi — tugmada hajm ko'rsatilmaydi.
    """
    audio_formats = [f for f in info.formats if f.is_audio_only and f.filesize]
    # "audio" sifati saralashsiz `bestaudio` — ro'yxatdagi oxirgisi.
    plain_audio = audio_formats[-1].filesize or 0 if audio_formats else 0
    # Video bilan birga esa `acodec:aac`: AAC bo'lsa o'sha olinadi.
    aac = [f for f in audio_formats if _is_aac(f.acodec)]
    paired_audio = (aac[-1].filesize or 0) if aac else plain_audio

    sizes: dict[str, str] = {}
    for quality in offered:
        if quality == "audio":
            if plain_audio:
                sizes[quality] = _format_size(plain_audio)
            continue

        try:
            target = int(quality.rstrip("p"))
        except ValueError:
            continue

        candidates = [
            f
            for f in info.formats
            if not f.is_audio_only and f.res and f.res <= target and f.filesize
        ]
        if candidates:
            # `QUALITY_SORT` ning o'zi: avval eng katta mos o'lcham, so'ng H.264.
            best = max(f.res or 0 for f in candidates)
            at_best = [f for f in candidates if f.res == best]
            chosen = ([f for f in at_best if _is_h264(f.vcodec)] or at_best)[-1]
            sizes[quality] = _format_size((chosen.filesize or 0) + paired_audio)
    return sizes


#: Instagram CDN URL'idagi `stp` belgilari. O'lchamlar JSON'da BERILMAYDI
#: (anonim javobda nomzodda faqat `url` bor), lekin URL o'zi aytadi:
#: `c0.179.1440.1440a_` — kvadrat KESIM, `_p1080x1080` — nisbat saqlangan
#: holda sig'dirilgan, `_s1080x1080` — kesimning o'lchami.
_IG_CROP = re.compile(r"(?:^|_)c\d+\.\d+\.\d+\.\d+a(?:_|$)")
_IG_SIZE = re.compile(r"(?:^|_)[ps](\d+)x(\d+)(?:_|$)")


def _image_url(entry: dict[str, Any]) -> str | None:
    """Elementning eng katta, KESILMAGAN rasmi.

    O'lcham berilgan bo'lsa — eng kattasi. Berilmasa (Instagram) — URL'dagi
    `stp` belgisi bo'yicha: kesimlar tashlanadi, o'lcham belgisi umuman
    yo'q nomzod — asl rasm. 2026-09-11 RAW: `C55V-0Bt8WW` da asl (1080x1350)
    ro'yxatning BOSHIDA, collab `Db3A9Woi3Vu` da esa (1440x1799) OXIRIDA edi,
    birinchi o'rinda esa 1080x1080 kvadrat kesim turardi. yt-dlp'ning o'z
    "eng yaxshi" tanlovi ikkalasida ham 720x900 edi.
    """
    thumbs = [t for t in entry.get("thumbnails") or [] if isinstance(t, dict) and t.get("url")]
    if not thumbs:
        return None
    sized = [t for t in thumbs if t.get("width") and t.get("height")]
    if sized:
        return str(max(sized, key=lambda t: int(t["width"]) * int(t["height"]))["url"])

    best: str | None = None
    best_rank = -1
    for thumb in thumbs:
        stp = (parse_qs(urlparse(str(thumb["url"])).query).get("stp") or [""])[0]
        if _IG_CROP.search(stp):
            continue
        size = _IG_SIZE.search(stp)
        # O'lcham belgisi yo'q — cheklanmagan, ya'ni asl rasm.
        rank = int(size.group(1)) * int(size.group(2)) if size else sys.maxsize
        if rank > best_rank:
            best, best_rank = str(thumb["url"]), rank
    return best or str(thumbs[0]["url"])


def _is_h264(codec: str | None) -> bool:
    """yt-dlp kodek satri H.264 mi (`avc1.4d401f`, `h264`)."""
    if not codec:
        return False
    return codec.startswith("avc1") or codec in ("h264", "avc")


def _is_aac(codec: str | None) -> bool:
    """yt-dlp kodek satri AAC mi (`mp4a.40.2`, `aac`)."""
    if not codec:
        return False
    return codec.startswith("mp4a") or codec == "aac"


def _format_size(size_bytes: int) -> str:
    """Baytlarni o'qiladigan hajmga aylantiradi.

    Pastki bosqich ham kerak: usiz 1 MB dan kichik hamma narsa `0.0 MB`
    bo'lardi va sifat tugmalari bir-biridan farq qilmasdi — jonli sinovda
    72 KB lik videoda uchala tugma ham `0.0 MB` ko'rsatdi.
    """
    mb = size_bytes / 1_048_576
    if mb >= 1024:
        return f"{mb / 1024:.1f} GB"
    if mb < 1:
        # `max` bilan: 1 KB dan kichik hajm ham `0 KB` bo'lib chiqmasin —
        # tuzatilayotgan muammoning aynan o'zi takrorlanardi.
        return f"{max(1, round(size_bytes / 1024))} KB"
    return f"{mb:.1f} MB"
