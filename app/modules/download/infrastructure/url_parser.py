"""Havoladan platforma va media identifikatorini aniqlash.

Qo'llab-quvvatlanadigan platformalar ro'yxati **dinamik** (`platforms.enabled`),
shuning uchun bu modul faqat tanib olishni biladi; qaysi biri yoqilganini
`DownloadService` sozlamalardan so'raydi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import ParseResult, parse_qs, urlparse

from app.shared.core.errors import InstagramAudioPageError, UnsupportedUrlError


@dataclass(frozen=True, slots=True)
class ParsedUrl:
    """Tanib olingan havola."""

    platform: str
    media_id: str
    canonical_url: str
    original_url: str
    #: Havolada `?t=` bo'lsa — o'ynatish boshlanadigan soniya. Fayl kesilmaydi,
    #: video to'liq qoladi; bu faqat Telegram pleyeriga ko'rsatma.
    start_s: int | None = None
    #: Natijani keshlash mumkinmi. Instagram highlight'i O'ZGARADI — muallif
    #: unga yangi story qo'shib boradi, ya'ni ID bir xil qolib tarkib
    #: o'zgaradi va kesh eskirgan to'plamni qaytarardi.
    cacheable: bool = True
    #: `media` — post, video, story. `avatar` — Instagram profil havolasi:
    #: profil rasmi yuboriladi, sifat tanlovi yo'q.
    kind: str = "media"


#: Har bir platforma uchun: (host qismlari, media_id ni ajratuvchi naqshlar).
#: Naqsh `media` nomli guruhni qaytarishi shart.
_RULES: tuple[tuple[str, tuple[str, ...], tuple[re.Pattern[str], ...]], ...] = (
    (
        "youtube",
        ("youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com"),
        (
            re.compile(r"^/shorts/(?P<media>[\w-]{5,})"),
            re.compile(r"^/embed/(?P<media>[\w-]{5,})"),
            re.compile(r"^/live/(?P<media>[\w-]{5,})"),
            re.compile(r"^/(?P<media>[\w-]{11})$"),  # youtu.be/<id>
        ),
    ),
    (
        "instagram",
        ("instagram.com", "www.instagram.com", "m.instagram.com", "ddinstagram.com"),
        (
            # `/username/reel/ID` ham: yt-dlp uni qabul qiladi, bizniki rad
            # etardi (2026-09-11 RAW: `uniep_rasmiy/reel/Dc--loCslZ0` ishladi).
            re.compile(r"^/(?:[\w.]+/)?(?:reel|reels|p|tv)/(?P<media>[\w-]+)"),
            re.compile(r"^/stories/[^/]+/(?P<media>\d+)"),
        ),
    ),
    (
        "tiktok",
        ("tiktok.com", "www.tiktok.com", "vm.tiktok.com", "vt.tiktok.com", "m.tiktok.com"),
        (
            re.compile(r"^/@[^/]+/video/(?P<media>\d+)"),
            re.compile(r"^/(?P<media>[A-Za-z0-9]{5,})/?$"),  # qisqa havola
        ),
    ),
    (
        "vk",
        ("vk.com", "m.vk.com", "vkvideo.ru"),
        (
            re.compile(r"^/video(?P<media>-?\d+_\d+)"),
            re.compile(r"^/clip(?P<media>-?\d+_\d+)"),
        ),
    ),
    (
        "twitter",
        ("twitter.com", "x.com", "mobile.twitter.com", "fxtwitter.com"),
        (re.compile(r"^/[^/]+/status/(?P<media>\d+)"),),
    ),
    (
        "facebook",
        ("facebook.com", "www.facebook.com", "fb.watch", "m.facebook.com"),
        (
            re.compile(r"^/reel/(?P<media>\d+)"),
            re.compile(r"^/watch/?$"),  # ?v=<id>
            re.compile(r"^/[^/]+/videos/(?P<media>\d+)"),
            re.compile(r"^/(?P<media>[A-Za-z0-9_-]{5,})/?$"),  # fb.watch qisqa havola
        ),
    ),
    (
        "pinterest",
        ("pinterest.com", "www.pinterest.com", "pin.it", "ru.pinterest.com"),
        (
            re.compile(r"^/pin/(?P<media>\d+)"),
            re.compile(r"^/(?P<media>[A-Za-z0-9]{5,})/?$"),  # pin.it qisqa havola
        ),
    ),
)

#: Havoladan olib tashlanadigan kuzatuv (tracking) parametrlari.
_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "igsh",
        "igsi",
        "igshid",
        "feature",
        "si",
        "_t",
        "_r",
        "fbclid",
        "gclid",
    }
)

_URL_IN_TEXT = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
#: Havola gap ichida kelganda tinish belgisi unga yopishib qoladi:
#: `(https://youtu.be/x)` yoki `https://youtu.be/x.` — natijada `media_id`
#: `x)` bo'lib chiqadi va havola "tanilmadi" deb rad etiladi. Odamlar esa
#: aynan shunday yozadi.
_TRAILING = ".,;:!?)]}»\"'"

#: `media_id` faqat shu belgilardan iborat bo'lishi mumkin.
#:
#: Bu qiymat keyinchalik kesh kalitiga, fayl nomiga va yt-dlp/ffmpeg
#: argumentlariga tushadi. Qobiq metabelgilari (`;`, `|`, `$`, backtick),
#: bo'shliq, slash va boshqaruv belgilari o'tib ketsa — buyruq in'ektsiyasi
#: va yo'ldan chiqish (path traversal) xavfi paydo bo'ladi. Shu sababli
#: ruxsat etilgan belgilar ro'yxati qat'iy: harflar, raqamlar, `_` va `-`.
_SAFE_MEDIA_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

#: Havolada umuman bo'lmasligi kerak bo'lgan boshqaruv belgilari.
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def find_urls(text: str) -> list[str]:
    """Matndan barcha havolalarni ajratib oladi.

    Oxiridagi tinish belgilari kesiladi. Ochilmagan yopuvchi qavs ham
    shunday: `(havola)` da qavs havolaning bir qismi emas, lekin
    `youtube.com/watch?v=x&list=(y)` da bo'lishi mumkin — shuning uchun
    faqat juftsiz qolgani olib tashlanadi.
    """
    found: list[str] = []
    for url in _URL_IN_TEXT.findall(text or ""):
        while url and url[-1] in _TRAILING:
            if url[-1] == ")" and url.count("(") >= url.count(")"):
                break
            url = url[:-1]
        if url:
            found.append(url)
    return found


def _normalize_host(host: str) -> str:
    """`www.` prefiksini olib tashlaydi va kichik harfga keltiradi."""
    return host.lower().removeprefix("www.")


def parse(url: str) -> ParsedUrl:
    """Havolani tanib, platforma va media identifikatorini qaytaradi.

    Raises:
        UnsupportedUrlError: havola formati noto'g'ri yoki platforma tanilmadi.
    """
    candidate = (url or "").strip()
    if not candidate:
        raise UnsupportedUrlError("bo'sh havola")

    # Boshqaruv belgilari (null bayt, satr ko'chirish) — log in'ektsiyasi va
    # HTTP header ajratish uchun ishlatiladi. Ular hech qachon qonuniy emas.
    if _CONTROL_CHARS.search(candidate):
        raise UnsupportedUrlError("havolada boshqaruv belgilari bor", url=url)

    # Yalang Instagram username: `texno__bazzar` yoki `@user.name`.
    # Bu `https://texno__bazzar` kabi soxta hostga aylanmasin.
    if handle := instagram_handle(candidate):
        return _build(
            "instagram",
            handle.replace(".", "-"),
            url,
            cacheable=False,
            kind="avatar",
        )

    if "://" not in candidate:
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https"):
        raise UnsupportedUrlError(f"qo'llab-quvvatlanmaydigan sxema: {parsed.scheme}", url=url)

    host = _normalize_host(parsed.hostname or "")
    if not host:
        raise UnsupportedUrlError("havolada host yo'q", url=url)

    path = parsed.path.rstrip("/") or "/"
    query = parse_qs(parsed.query)
    start_s = _start_seconds(parsed)

    if host in ("t.me", "telegram.me"):
        start = (query.get("start") or [""])[0]
        if handle := instagram_deeplink(start):
            return _build(
                "instagram",
                handle.replace(".", "-"),
                f"https://www.instagram.com/{handle}/",
                cacheable=False,
                kind="avatar",
            )

    for platform, hosts, patterns in _RULES:
        if host not in {_normalize_host(h) for h in hosts}:
            continue

        # YouTube va Facebook uchun `?v=<id>` alohida holat.
        if platform in ("youtube", "facebook") and (video_ids := query.get("v")):
            return _build(platform, video_ids[0], url, start_s)

        if platform == "instagram" and _IG_AUDIO.match(path):
            raise InstagramAudioPageError("instagram musiqa sahifasi", url=url)

        for pattern in patterns:
            match = pattern.match(path)
            if match is None:
                continue
            media_id = match.groupdict().get("media") or ""
            if not media_id:
                continue
            cacheable = not (platform == "instagram" and path.startswith("/stories/highlights/"))
            return _build(platform, media_id, url, start_s, cacheable=cacheable)

        if platform == "instagram" and (username := _ig_profile(path)):
            # Profil havolasi — HD profil rasmi (2026-09-11, 14-qaror).
            # Keshlanmaydi: rasm almashadi, havola esa o'sha qoladi. `.`
            # ID'da ruxsat etilmagan, Instagram username'ida esa `-` bo'lmaydi
            # — almashtirish ikki tomonga ham aniq.
            return _build(platform, username.replace(".", "-"), url, cacheable=False, kind="avatar")

        raise UnsupportedUrlError(f"{platform} havolasidan media aniqlanmadi", url=url)

    raise UnsupportedUrlError(f"tanilmagan platforma: {host}", url=url)


#: Instagram musiqa sahifasi — media emas (`InstagramAudioPageError`).
_IG_AUDIO = re.compile(r"^/reels?/audio/")

#: Instagram profil havolasi: `/<username>`. Username — harf, raqam, `.` va
#: `_`, 30 belgigacha.
_IG_PROFILE = re.compile(r"^/(?P<user>[A-Za-z0-9._]{1,30})$")

#: Instagram'ning o'z sahifalari — ular username emas.
_IG_RESERVED = frozenset(
    {
        "p",
        "reel",
        "reels",
        "tv",
        "stories",
        "explore",
        "accounts",
        "direct",
        "about",
        "legal",
        "developer",
        "web",
        "api",
        "challenge",
        "emails",
        "privacy",
        "terms",
        "session",
        "graphql",
        "static",
        "help",
        "archive",
        "directory",
        "login",
        "logout",
        "create",
        "share",
        "studio",
        "ads",
        "business",
        "creator",
        "download",
        "signup",
        "register",
        "live",
        "shop",
        "checkout",
        "location",
        "music",
        "igtv",
        "tags",
        "badges",
    }
)

#: `config_file.json` kabi fayl nomlari Instagram username emas.
#: `.in` kabi TLD bu yerda yo'q — `collabwithcreator.in` haqiqiy username.
_IG_FILE_SUFFIXES = frozenset(
    {
        "json",
        "txt",
        "py",
        "jpg",
        "jpeg",
        "png",
        "gif",
        "webp",
        "svg",
        "mp4",
        "mov",
        "mp3",
        "wav",
        "pdf",
        "zip",
        "rar",
        "7z",
        "log",
        "csv",
        "xml",
        "html",
        "htm",
        "js",
        "ts",
        "css",
        "yml",
        "yaml",
        "md",
        "ini",
        "env",
        "sh",
        "exe",
        "apk",
        "sql",
        "db",
        "bak",
        "tmp",
        "conf",
        "doc",
        "docx",
        "xls",
        "xlsx",
    }
)


def _ig_profile(path: str) -> str | None:
    """Profil havolasidagi username; profil bo'lmasa `None`."""
    match = _IG_PROFILE.match(path)
    if match is None or match.group("user").lower() in _IG_RESERVED:
        return None
    return match.group("user")


def instagram_handle(text: str) -> str | None:
    """Xabar butunligicha Instagram username bo'lsa uni qaytaradi.

    Qabul:
    * `@username` — Instagram qoidasidagi har qanday yaroqli nom
    * `texno__bazzar` — `@` yo'q, lekin `_` bor (oddiy so'zlar `salom`
      kabi Instagram so'roviga aylanmasin)

    Rad:
    * bo'shliq, `/`, `://` (havola boshqa yo'ldan o'tadi)
    * boshida/oxirida `.`, ketma-ket `..`
    * Instagram'ning o'z sahifalari (`explore`, `reels`, …)
    """
    raw = (text or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if "/" in raw or "://" in raw:
        return None
    tagged = raw.startswith("@")
    candidate = raw[1:] if tagged else raw
    if not _IG_HANDLE_BODY.fullmatch(candidate):
        return None
    if candidate.startswith(".") or candidate.endswith(".") or ".." in candidate:
        return None
    if candidate.lower() in _IG_RESERVED:
        return None
    if not any(ch.isalnum() for ch in candidate):
        return None
    _stem, dot, suffix = candidate.rpartition(".")
    if dot and suffix.lower() in _IG_FILE_SUFFIXES:
        return None
    if not tagged and "_" not in candidate:
        return None
    return candidate


#: Instagram username tanasi: 1-30 belgi, harf/raqam/`.`/`_`.
_IG_HANDLE_BODY = re.compile(r"^[A-Za-z0-9._]{1,30}$")
#: Telegram `?start=` faqat `A-Za-z0-9_-` (64 belgi). Instagram `.` ni
#: qabul qiladi, `-` ni esa yo'q — shuning uchun `.` -> `--`.
#: `https://t.me/Bot?instagram/user` Telegram'da ISHLAMAYDI (noma'lum
#: query, `/` taqiqlangan). Kanonik: `?start=ig-texno__bazzar`.
_IG_DEEPLINK_PREFIXES = ("instagram-", "ig-")
_IG_DEEPLINK_SLASH = re.compile(r"^(?:instagram|ig)/(.+)$", re.IGNORECASE)


def encode_instagram_deeplink(username: str) -> str | None:
    """`?start=` payload: `ig-texno__bazzar`. Yaroqsiz nom — `None`."""
    handle = instagram_handle("@" + (username or "").lstrip("@"))
    if handle is None:
        return None
    return "ig-" + handle.replace(".", "--")


def instagram_start_url(bot_username: str, username: str) -> str | None:
    """Ulashish havolasi: `https://t.me/Bot?start=ig-texno__bazzar`."""
    payload = encode_instagram_deeplink(username)
    bot = (bot_username or "").lstrip("@")
    if payload is None or not bot:
        return None
    return f"https://t.me/{bot}?start={payload}"


def instagram_deeplink(payload: str | None) -> str | None:
    """`/start` argumentidan Instagram username.

    Qabul: `ig-texno__bazzar`, `instagram-texno__bazzar`,
    `instagram/texno__bazzar` (chatda yozilgan `/start` uchun).
    `ref_` / `utm_` tegilmaydi.
    """
    raw = (payload or "").strip()
    if not raw:
        return None
    body: str | None = None
    slash = _IG_DEEPLINK_SLASH.match(raw)
    if slash:
        body = slash.group(1)
    else:
        folded = raw.casefold()
        for prefix in _IG_DEEPLINK_PREFIXES:
            if folded.startswith(prefix):
                body = raw[len(prefix) :]
                break
    if not body:
        return None
    decoded = body.replace("--", ".").lstrip("@")
    return instagram_handle("@" + decoded)


def instagram_profile(url: str) -> str | None:
    """Instagram profil havolasidagi username; boshqa havola bo'lsa `None`."""
    try:
        parsed = parse(url)
    except UnsupportedUrlError:
        return None
    return parsed.media_id.replace("-", ".") if parsed.kind == "avatar" else None


#: `?t=` va `#t=` qiymatlari: `142`, `142s`, `2m22s`, `1h2m3s`.
_TIMESTAMP = re.compile(r"^(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s?)?$", re.IGNORECASE)
#: Mantiqiy shift — undan kattasi xato yoki hazil.
_MAX_START_S = 24 * 3600


def _start_seconds(parsed: ParseResult) -> int | None:
    """Havoladagi vaqt belgisini soniyaga aylantiradi.

    YouTube "ulashish" tugmasi vaqtni o'zi qo'shadi, shuning uchun bu qiymat
    tez-tez uchraydi. Tanib bo'lmasa `None` qaytadi — havola baribir
    ishlashi kerak.
    """
    raw = ""
    for source in (parse_qs(parsed.query).get("t"), parse_qs(parsed.fragment).get("t")):
        if source:
            raw = source[0].strip()
            break
    if not raw:
        return None

    match = _TIMESTAMP.match(raw)
    if match is None:
        return None
    parts = match.groupdict()
    if not any(parts.values()):
        return None

    total = int(parts["h"] or 0) * 3600 + int(parts["m"] or 0) * 60 + int(parts["s"] or 0)
    return total if 0 < total <= _MAX_START_S else None


def _build(
    platform: str,
    media_id: str,
    original_url: str,
    start_s: int | None = None,
    *,
    cacheable: bool = True,
    kind: str = "media",
) -> ParsedUrl:
    """`media_id` ni qat'iy tekshirib, natijani quradi.

    Raises:
        UnsupportedUrlError: identifikator ruxsat etilgan belgilardan iborat emas.
    """
    if not _SAFE_MEDIA_ID.match(media_id):
        raise UnsupportedUrlError(
            f"{platform} identifikatori ruxsat etilmagan belgilardan iborat",
            url=original_url,
            platform=platform,
        )
    return ParsedUrl(
        platform,
        media_id,
        _canonical(platform, media_id, kind),
        original_url,
        start_s,
        cacheable=cacheable,
        kind=kind,
    )


def _canonical(platform: str, media_id: str, kind: str = "media") -> str:
    """Kesh kaliti sifatida ishlatiladigan barqaror havola."""
    match platform:
        case "youtube":
            return f"https://www.youtube.com/watch?v={media_id}"
        case "instagram" if kind == "avatar":
            return f"https://www.instagram.com/{media_id.replace('-', '.')}/"
        case "instagram":
            return f"https://www.instagram.com/reel/{media_id}/"
        case "tiktok":
            return f"https://www.tiktok.com/video/{media_id}"
        case "vk":
            return f"https://vk.com/video{media_id}"
        case "twitter":
            return f"https://x.com/i/status/{media_id}"
        case "facebook":
            return f"https://www.facebook.com/watch/?v={media_id}"
        case "pinterest":
            return f"https://www.pinterest.com/pin/{media_id}/"
        case _:  # pragma: no cover — `_RULES` bilan chegaralangan
            return f"https://{platform}/{media_id}"


def strip_tracking(url: str) -> str:
    """Kuzatuv parametrlarini olib tashlaydi (kesh kaliti barqaror bo'lishi uchun)."""
    parsed = urlparse(url)
    if not parsed.query:
        return url
    kept = {k: v for k, v in parse_qs(parsed.query).items() if k.lower() not in _TRACKING_PARAMS}
    query = "&".join(f"{k}={v[0]}" for k, v in kept.items())
    rebuilt = parsed._replace(query=query)
    return rebuilt.geturl()
