"""ffmpeg orqali media ustida amallar.

Hozircha bitta amal: video kesish (trim). Bu chuqurlik feature'laridan biri
va raqobatchilardan faqat bittasida bor (`docs/research/bot-testlari.md`).

ffmpeg alohida jarayonda ishga tushiriladi va argumentlar **ro'yxat** sifatida
uzatiladi — qobiq ishtirok etmaydi, shuning uchun fayl nomidagi maxsus belgilar
buyruqqa aylanib ketolmaydi.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import structlog

from app.shared.core.errors import TezSaverError

logger = structlog.get_logger(__name__)


class MediaToolError(TezSaverError):
    """ffmpeg amali bajarilmadi."""

    message_key = "error.media_tool_failed"


class FfmpegNotAvailableError(MediaToolError):
    """Tizimda ffmpeg topilmadi."""

    message_key = "error.ffmpeg_missing"


@dataclass(frozen=True, slots=True)
class TrimRequest:
    """Kesish so'rovi."""

    source: Path
    destination: Path
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        """Kesilgan bo'lakning davomiyligi."""
        return self.end_s - self.start_s

    def validate(self) -> None:
        """So'rovning mantiqiy to'g'riligini tekshiradi.

        Raises:
            MediaToolError: vaqt oralig'i noto'g'ri yoki manba yo'q.
        """
        if not self.source.exists():
            raise MediaToolError("manba fayl topilmadi", path=str(self.source))
        if self.start_s < 0:
            raise MediaToolError("boshlanish vaqti manfiy bo'lolmaydi", start=self.start_s)
        if self.end_s <= self.start_s:
            raise MediaToolError(
                "tugash vaqti boshlanishdan katta bo'lishi kerak",
                start=self.start_s,
                end=self.end_s,
            )


def ffmpeg_path() -> str | None:
    """Tizimdagi ffmpeg yo'li; topilmasa `None`."""
    return shutil.which("ffmpeg")


def ffprobe_path() -> str | None:
    """Tizimdagi ffprobe yo'li; topilmasa `None`."""
    return shutil.which("ffprobe")


async def probe_duration(path: Path) -> float | None:
    """Fayl davomiyligini soniyalarda qaytaradi.

    Ishlab chiqarish oqimi buni chaqirmaydi: davomiylik yt-dlp
    metadatasidan keladi va qo'shimcha `ffprobe` chaqiruvi ortiqcha
    bo'lardi. Kesish testlari natijani shu funksiya bilan o'lchaydi.
    """
    binary = ffprobe_path()
    if binary is None:
        return None

    code, stdout, _ = await _run(
        [
            binary,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if code != 0:
        return None
    try:
        return float(stdout.strip())
    except ValueError:
        return None


async def probe_dimensions(path: Path) -> tuple[int, int] | None:
    """Videoning piksel o'lchamlarini qaytaradi; aniqlanmasa `None`.

    yt-dlp ba'zi manbalarda (kuzatilgani: Facebook) `width`/`height` ni
    bermaydi. O'lchamsiz yuborilgan video nisbatini Telegram o'zi taxmin
    qiladi va vertikal videolarni noto'g'ri kadrda ko'rsatadi. Fayl allaqachon
    diskda bo'lgani uchun uni o'qib aniqlash arzon.
    """
    binary = ffprobe_path()
    if binary is None:
        return None

    code, stdout, _ = await _run(
        [
            binary,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=s=x:p=0",
            str(path),
        ]
    )
    if code != 0:
        return None
    try:
        width, height = (int(part) for part in stdout.strip().split("x", 1))
    except ValueError:
        return None
    return (width, height) if width > 0 and height > 0 else None


#: Telegram'ning HAMMA mijozlari o'ynaydigan kodeklar.
#:
#: 2026-09-11 da o'lchandi va manba bilan tasdiqlandi: Instagram DASH'ni
#: faqat VP9 da beradi, YouTube esa standart saralashda AV1 ni tanlaydi.
#: iPhone'dagi Telegram ikkalasini ham o'ynamaydi — VP9 mp4 "ovoz bor,
#: video xira" bo'lib qoladi (Telegram-iOS #811), AV1 va Opus esa umuman
#: qo'llab-quvvatlanmaydi (Telegram-iOS #2127).
COMPATIBLE_VIDEO = frozenset({"h264"})
COMPATIBLE_AUDIO = frozenset({"aac", "mp3"})


async def probe_codecs(path: Path) -> tuple[str | None, str | None]:
    """Birinchi video va audio oqimining kodek nomi: `("vp9", "opus")`.

    Ilova qilingan muqova (MP3 ichidagi rasm) video oqim hisoblanmaydi —
    aks holda muqovali qo'shiq "video" deb qayta kodlanardi.
    """
    binary = ffprobe_path()
    if binary is None:
        return None, None

    code, stdout, _ = await _run(
        [
            binary,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name:stream_disposition=attached_pic",
            "-of",
            "json",
            str(path),
        ]
    )
    if code != 0:
        return None, None
    try:
        streams = json.loads(stdout or "{}").get("streams", [])
    except json.JSONDecodeError:
        return None, None

    def first(kind: str) -> str | None:
        for stream in streams:
            if stream.get("codec_type") != kind:
                continue
            if (stream.get("disposition") or {}).get("attached_pic"):
                continue
            return str(stream.get("codec_name") or "") or None
        return None

    return first("video"), first("audio")


async def make_compatible(source: Path, destination: Path, *, preset: str, crf: int) -> Path | None:
    """Telegram o'ynamaydigan kodeklarni moslashtiradi; kerak bo'lmasa `None`.

    Faqat mos KELMAGAN oqim qayta kodlanadi, qolgani nusxalanadi: H.264
    videoli, lekin Opus audioli fayl uchun videoga tegilmaydi. O'lchandi:
    18 soniyalik 720x1280 VP9 klip `veryfast` bilan 0.94 s da o'tadi.

    Raises:
        FfmpegNotAvailableError: ffmpeg o'rnatilmagan.
        MediaToolError: ffmpeg natija bermadi.
    """
    video, audio = await probe_codecs(source)
    if video is None:
        return None  # audio yoki rasm — video oqimi yo'q

    video_ok = video in COMPATIBLE_VIDEO
    audio_ok = audio is None or audio in COMPATIBLE_AUDIO
    if video_ok and audio_ok:
        return None

    binary = ffmpeg_path()
    if binary is None:
        raise FfmpegNotAvailableError("ffmpeg topilmadi")

    video_args = (
        ["-c:v", "copy"]
        if video_ok
        # `yuv420p` SHART: 10-bitli yoki 4:4:4 H.264 ni ham iOS o'ynamaydi.
        else ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"]
    )
    audio_args = ["-c:a", "copy"] if audio_ok else ["-c:a", "aac", "-b:a", "160k"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        binary,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        *video_args,
        *audio_args,
        # Moov atomi boshga: Telegram pleyeri faylni to'liq yuklamasdan o'ynatadi.
        "-movflags",
        "+faststart",
        str(destination),
    ]
    code, _, stderr = await _run(command)
    if code != 0 or not await asyncio.to_thread(_has_content, destination):
        await asyncio.to_thread(destination.unlink, True)
        raise MediaToolError(
            f"ffmpeg kodekni moslay olmadi: {stderr.strip()[:300]}",
            source=str(source),
            video=video,
            audio=audio,
        )
    logger.info("codec_converted", file_name=source.name, video=video, audio=audio)
    return destination


async def to_jpeg(source: Path, destination: Path) -> Path:
    """Istalgan rasmni (WebP, PNG, HEIC...) JPEG ga o'giradi.

    Instagram rasmlarni WebP da beradi. `sendPhoto` uchun JPEG — eng
    ishonchli shakl; mavjud Pinterest yo'li ham shunday qiladi.

    Manba FAQAT mahalliy fayl: masofaviy URL ffmpeg'ga berilmaydi, chunki
    ffmpeg `file:`, `concat:` kabi protokollarni ham o'qiydi — Instagram
    javobidagi soxta manzil mahalliy faylni foydalanuvchiga yuborishi mumkin.

    Raises:
        FfmpegNotAvailableError: ffmpeg o'rnatilmagan.
        MediaToolError: rasm o'girilmadi.
    """
    binary = ffmpeg_path()
    if binary is None:
        raise FfmpegNotAvailableError("ffmpeg topilmadi")
    command = [
        binary,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(source),
        "-frames:v",
        "1",
        # 2 — JPEG'ning eng yuqori amaliy sifati; asl o'lcham saqlanadi.
        "-q:v",
        "2",
        str(destination),
    ]
    code, _, stderr = await _run(command)
    if code != 0 or not await asyncio.to_thread(_has_content, destination):
        await asyncio.to_thread(destination.unlink, True)
        raise MediaToolError(
            f"rasm JPEG ga o'girilmadi: {stderr.strip()[:300]}", source=str(source)
        )
    return destination


async def trim(request: TrimRequest, *, accurate: bool = True, preset: str = "veryfast") -> Path:
    """Videoni kesadi va yangi fayl yo'lini qaytaradi.

    Ikki rejim bor va tanlov `downloader.trim_accurate` sozlamasi bilan
    boshqariladi:

    * **Aniq** (standart) — video qayta kodlanadi, shuning uchun kesim
      so'ralgan vaqtda aynan bajariladi. Foydalanuvchi `00:30 - 01:15`
      so'raganda aynan shuni olishi kerak.
    * **Tez** — `-c copy`, qayta kodlash yo'q. Bir necha barobar tez va
      sifat yo'qolmaydi, lekin kesim eng yaqin kalit kadrga tushadi. Kalit
      kadrlar siyrak videoda farq bir necha soniyagacha bo'lishi mumkin.

    Args:
        request: kesish parametrlari.
        accurate: aniq rejim yoqilganmi.
        preset: aniq rejimda x264 preseti.

    Raises:
        FfmpegNotAvailableError: ffmpeg o'rnatilmagan.
        MediaToolError: kesish bajarilmadi.
    """
    request.validate()

    binary = ffmpeg_path()
    if binary is None:
        raise FfmpegNotAvailableError("ffmpeg tizimda topilmadi")

    request.destination.parent.mkdir(parents=True, exist_ok=True)

    if accurate:
        # `-ss` va `-to` kirishdan KEYIN — chiqish bo'yicha izlash, kadrga aniq.
        command = [
            binary,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(request.source),
            "-ss",
            f"{request.start_s:.3f}",
            "-to",
            f"{request.end_s:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-c:a",
            "aac",
            "-avoid_negative_ts",
            "make_zero",
            str(request.destination),
        ]
    else:
        # `-ss` kirishdan OLDIN — tez izlash, lekin kalit kadrga tortiladi.
        command = [
            binary,
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{request.start_s:.3f}",
            "-to",
            f"{request.end_s:.3f}",
            "-i",
            str(request.source),
            "-c",
            "copy",
            "-avoid_negative_ts",
            "make_zero",
            str(request.destination),
        ]

    code, _, stderr = await _run(command)

    if code != 0 or not request.destination.exists():
        raise MediaToolError(
            f"ffmpeg kesishni bajarmadi: {stderr.strip()[:300]}",
            source=str(request.source),
            code=code,
        )

    logger.debug(
        "video_trimmed",
        source_file=request.source.name,
        output_file=request.destination.name,
        duration_s=format(request.duration_s, ".1f"),
    )
    return request.destination


def _has_content(path: Path) -> bool:
    """Fayl bor va bo'sh emas — ffmpeg ba'zan 0 kodi bilan bo'sh fayl qoldiradi."""
    return path.exists() and path.stat().st_size > 0


async def _run(command: list[str]) -> tuple[int, str, str]:
    """Buyruqni qobiqsiz ishga tushiradi va natijani qaytaradi."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    return process.returncode or 0, stdout.decode(errors="replace"), stderr.decode(errors="replace")
