"""Yuklash oqimining orkestratori.

Bosqichlar ketma-ketligi:

1. Havolani tanish va platforma yoqilganini tekshirish
2. So'rov chastotasi (rate limit)
3. Homiy gate (PRO bo'lmasa)
4. Kunlik limit
5. Kesh — topilsa yt-dlp umuman ishga tushmaydi
6. Parallel vazifa o'rni va haqiqiy yuklash

Har bir bosqich sozlamalardan o'qiydi, shuning uchun admin xatti-harakatni
ish vaqtida o'zgartira oladi.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

import structlog
from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.download.infrastructure import url_parser
from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.extractor import DownloadedFile, Extractor
from app.modules.download.infrastructure.media_tools import MediaToolError, TrimRequest
from app.modules.download.infrastructure.media_tools import trim as trim_media
from app.modules.download.infrastructure.model import Download, DownloadStatus, MediaCache
from app.modules.download.infrastructure.time_range import TimeRange
from app.modules.download.infrastructure.url_parser import ParsedUrl
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateChannel, GateService
from app.modules.users.infrastructure.model import User
from app.shared.core.db import session_scope
from app.shared.core.errors import DailyLimitReachedError, JobTimeoutError, UnsupportedUrlError

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class HistoryPage:
    """Tarixning bitta sahifasi va keyingisi bor-yo'qligi.

    `has_more` alohida so'rovsiz keladi: `history()` sahifadan bitta
    ortiq qator o'qiydi. Ilgari buning uchun `history_count()` chaqirilar
    va u `GROUP BY` bilan butun tarixni sanardi — 100 000 yuklashli
    foydalanuvchida 302 ms (2026-09-10, miqyos.md). O'lchandi:
    `COUNT(DISTINCT)` 211 ms, `LIMIT` bilan chegaralash esa umuman
    yordam bermaydi (248 ms, `type=ALL`) — `GROUP BY` guruhlarni topish
    uchun baribir hamma qatorni o'qishi kerak.
    """

    rows: list[Download]
    has_more: bool


#: `history()` takrorlarni Python'da yig'adi, shuning uchun bazadan
#: kerakligidan shuncha barobar ko'p qator so'raladi. Yetmasa oyna
#: ikkilantiriladi — ya'ni bu qiymat faqat odatdagi holatni tezlashtiradi.
_HISTORY_OVERFETCH = 4

#: Oyna shu qiymatdan oshmaydi. Chegarasiz ikkilantirish bitta videoni
#: minglab marta yuklagan foydalanuvchida butun tarixni xotiraga tortardi:
#: takror doim yig'ilib ketgani uchun sahifa to'lmaydi va oyna jadval
#: hajmigacha o'sardi. Chegaraga yetganda sahifa qisqa chiqishi mumkin —
#: bu xotirani portlatishdan yaxshiroq.
_HISTORY_MAX_FETCH = 5_000


class Outcome(StrEnum):
    """Tayyorgarlik bosqichining natijasi."""

    READY = "ready"
    GATE_REQUIRED = "gate_required"
    MAINTENANCE = "maintenance"
    PLATFORM_DISABLED = "platform_disabled"


@dataclass(frozen=True, slots=True)
class PreparedRequest:
    """Tekshiruvlardan o'tgan (yoki to'xtatilgan) so'rov."""

    outcome: Outcome
    parsed: ParsedUrl | None = None
    quality: str = ""
    gate_channels: tuple[GateChannel, ...] = ()
    is_pro: bool = False

    @property
    def is_ready(self) -> bool:
        """Yuklashga tayyormi?"""
        return self.outcome is Outcome.READY


@dataclass(frozen=True, slots=True)
class DownloadResult:
    """Bitta media element natijasi."""

    download_id: int
    from_cache: bool
    file_id: str | None
    file_path: Path | None
    title: str
    size: int | None
    duration_s: int | None
    media_type: str
    item_index: int = 0
    # Faqat yangi yuklashda to'ldiriladi: kesh hit'da o'lchamlarni Telegram
    # `file_id` bilan birga saqlaydi, qayta uzatish shart emas.
    width: int | None = None
    height: int | None = None
    cover_path: Path | None = None
    uploader: str | None = None
    uploader_id: str | None = None
    view_count: int | None = None
    thumbnail_url: str | None = None
    #: Instagram posti: to'liq matn, layk va izohlar, mualliflar — caption
    #: uchun. Boshqa platformalarda bo'sh.
    description: str | None = None
    like_count: int | None = None
    comment_count: int | None = None
    authors: tuple[str, ...] = ()
    #: Subtitle fayllari (.srt). Faqat yangi yuklashda bo'ladi: `media_cache`
    #: video `file_id` sini saqlaydi, subtitle esa keshlanmaydi — kesh hit'ida
    #: video bir zumda keladi, subtitlesiz.
    subtitle_paths: list[Path] = field(default_factory=list)
    #: Natija KESHLANMASLIGI kerak. Kesilgan bo'lak faqat shu so'rovga
    #: tegishli: kesh kaliti `(platforma, media_id, sifat)` dan iborat va
    #: oraliqni bilmaydi, ya'ni kesilgan nusxa o'sha kalitni egallab,
    #: keyingi HAR QANDAY so'rovga qaytarilardi. 2026-09-10 jonli sinovda
    #: aynan shu yuz berdi: oraliqsiz so'ragan odam boshqa birovning 7
    #: soniyalik bo'lagini oldi.
    cacheable: bool = True


@dataclass(frozen=True, slots=True)
class DownloadBatch:
    """Yuklash natijasi. Karusel bo'lsa bir nechta element bo'ladi."""

    download_id: int
    from_cache: bool
    items: list[DownloadResult]

    @property
    def is_group(self) -> bool:
        """Bir nechta elementmi (karusel/albom)?"""
        return len(self.items) > 1

    @property
    def title(self) -> str:
        """Guruhning umumiy sarlavhasi (birinchi elementdan)."""
        return self.items[0].title if self.items else ""


#: Xom xatoda uchrashi mumkin bo'lgan maxfiy qiymatlar. Xato matni
#: yt-dlp'dan keladi va ichida to'liq URL, `Authorization` sarlavhasi yoki
#: cookie bo'lishi mumkin — ular bazaga tushmasligi kerak.
#: Kalit so'zdan KEYINGI hamma narsa o'chiriladi, faqat keyingi so'z emas:
#: `\S+` bilan "Authorization: Bearer eyJ…" da faqat "Bearer" o'chib,
#: token ochiq qolardi (test tutdi). Chegara — `,;)]` yoki 200 belgi.
#: Ba'zan foydali matn ham o'chib ketadi; token sizib chiqqanidan yaxshi.
_SECRET_IN_ERROR = re.compile(
    r"(?i)\b(token|cookie|authorization|bearer|password|passwd|api[_-]?key|secret)\b"
    r"[^,;)\]]{0,200}"
)

#: Bazadagi `error_detail` ustuni uzunligi.
_ERROR_DETAIL_MAX = 500


def _error_detail(exc: BaseException) -> str:
    """Xatoni qidiruvga yaroqli, lekin xavfsiz qatorga aylantiradi.

    Xato SINFI ham saqlanadi: `ExtractorError` ning matni platformadan
    platformaga o'zgaradi, sinf esa barqaror va guruhlashga yaraydi.
    """
    text = f"{type(exc).__name__}: {exc}".replace("\n", " ").strip()
    text = _SECRET_IN_ERROR.sub("[maxfiy]", text)
    return text[:_ERROR_DETAIL_MAX]


def _media_type(item: DownloadedFile) -> str:
    """Telegram uchun media turi.

    Rasm alohida: Pinterest pinlarining ko'pi va Instagram postlarining bir
    qismi videosiz keladi, ularni video sifatida yuborish xato beradi.
    """
    if item.is_audio:
        return "audio"
    return "photo" if item.is_photo else "video"


class DownloadService:
    """Yuklash oqimini boshqaradi."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        settings: SettingsService,
        limits: LimitService,
        gate: GateService,
        cache: CacheService,
        extractor: Extractor,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._limits = limits
        self._gate = gate
        self._cache = cache
        self._extractor = extractor

    # -------------------------------------------------------- tayyorgarlik

    async def _referral_bonus(self, tg_id: int, *, is_pro: bool) -> int:
        """Takliflardan qo'shiladigan kunlik yuklashlar.

        PRO obunachiga qo'shilmaydi: uning limiti allaqachon boshqa va
        ikkalasini qo'shish "cheksiz + bonus" degan ma'nosiz holat berardi.
        """
        if is_pro:
            return 0
        per_referral = await self._settings.get_int("limits.referral_bonus_downloads")
        if per_referral <= 0:
            return 0
        async with self._session_factory() as session:
            invited = await session.scalar(
                select(func.count())
                .select_from(User)
                .where(
                    User.invited_by == select(User.id).where(User.tg_id == tg_id).scalar_subquery()
                )
            )
        return int(invited or 0) * per_referral

    async def prepare(
        self,
        *,
        tg_id: int,
        url: str,
        is_pro: bool,
        is_admin: bool = False,
        quality: str | None = None,
    ) -> PreparedRequest:
        """So'rovni tekshiradi va keyingi qadamni aniqlaydi.

        Raises:
            UnsupportedUrlError: havola tanilmadi.
            RateLimitedError: so'rovlar juda tez-tez.
            DailyLimitReachedError: kunlik limit tugagan.
        """
        if await self._settings.get_bool("service.maintenance_mode") and not is_admin:
            return PreparedRequest(Outcome.MAINTENANCE)

        parsed = url_parser.parse(url)

        enabled = await self._settings.get_list("platforms.enabled")
        if parsed.platform not in enabled:
            return PreparedRequest(Outcome.PLATFORM_DISABLED, parsed=parsed)

        await self._limits.check_rate(tg_id)

        decision = await self._gate.check(tg_id, is_pro=is_pro)
        if decision.requires_action:
            return PreparedRequest(
                Outcome.GATE_REQUIRED,
                parsed=parsed,
                gate_channels=decision.missing,
                is_pro=is_pro,
            )

        await self._limits.check_daily(
            tg_id, is_pro=is_pro, bonus=await self._referral_bonus(tg_id, is_pro=is_pro)
        )

        chosen = quality or await self._settings.get_str("downloader.default_quality")
        return PreparedRequest(Outcome.READY, parsed=parsed, quality=chosen, is_pro=is_pro)

    # ------------------------------------------------------------- bajarish

    async def execute(
        self,
        *,
        user_db_id: int,
        tg_id: int,
        parsed: ParsedUrl,
        quality: str,
        is_pro: bool,
        paid: bool = False,
        trim: TimeRange | None = None,
        on_progress: Callable[[float], None] | None = None,
    ) -> DownloadBatch:
        """Yuklashni bajaradi: avval keshdan, topilmasa yt-dlp orqali.

        `paid` — fayl Stars evaziga sotilmoqda. Bunday nusxa alohida keshda
        yashaydi: bepul so'rov unga tegmaydi, lekin ikkinchi xaridor uchun
        qayta yuklash kerak bo'lmaydi.

        Karusel/albom bo'lsa barcha elementlar qaytariladi. Har element alohida
        kesh yozuvi bo'ladi.

        Raises:
            ConcurrencyLimitError: parallel vazifalar chegarasi to'ldi.
            ExtractorError: yuklab bo'lmadi.
        """
        started = datetime.now(UTC)
        download = await self._record_start(user_db_id=user_db_id, parsed=parsed, quality=quality)

        # Kesilgan bo'lak va o'zgaruvchan to'plam (Instagram highlight'i)
        # keshdan olinmaydi — ikkalasida ham kesh kaliti tarkibni aytmaydi.
        cached = (
            None
            if trim is not None or not parsed.cacheable
            else await self._cache.lookup_group(
                parsed.platform, parsed.media_id, quality, is_paid=paid
            )
        )
        if cached:
            await self._consume_quota(tg_id, is_pro=is_pro, download_id=download, started=started)
            await self._record_finish(
                download_id=download,
                status=DownloadStatus.DONE,
                file_id=cached[0].file_id,
                size=cached[0].file_size,
                from_cache=True,
                started=started,
            )
            logger.info(
                "cache_hit",
                platform=parsed.platform,
                media_id=parsed.media_id,
                quality=quality,
                cached_count=len(cached),
            )
            return DownloadBatch(
                download_id=download,
                from_cache=True,
                items=[
                    DownloadResult(
                        download_id=download,
                        from_cache=True,
                        file_id=item.file_id,
                        file_path=None,
                        title=item.title or parsed.media_id,
                        size=item.file_size,
                        duration_s=item.duration_s,
                        media_type=item.media_type,
                        item_index=item.item_index,
                        uploader=item.uploader,
                        uploader_id=item.uploader_id,
                        view_count=item.view_count,
                        thumbnail_url=item.thumbnail_url,
                        description=item.description,
                        like_count=item.like_count,
                        comment_count=item.comment_count,
                        authors=item.authors,
                    )
                    for item in cached
                ],
            )

        async with self._limits.job_slot(tg_id, is_pro=is_pro):
            try:
                # Foydalanuvchi yuborgan URL beriladi, canonical emas: canonical
                # faqat identifikatsiya uchun quriladi va qisqa havolalarda
                # mavjud bo'lmagan manzilga aylanadi (`vt.tiktok.com/ABC` →
                # `tiktok.com/video/ABC`). yt-dlp barcha haqiqiy shakllarni
                # o'zi taniydi va yo'naltirishlarni kuzatadi.
                # Vaqt chegarasi shu yerda: yt-dlp'ning `socket_timeout` i
                # HAR BIR SOKET uchun, umumiy ish uchun emas. Sekundiga bir
                # necha kilobayt oqib turgan manba unga hech qachon urilmaydi
                # va o'rinni cheksiz ushlab turadi — sakkiztasi shunday bo'lsa
                # butun bot "band" bo'lib qoladi.
                timeout = await self._settings.get_int("limits.job_timeout_seconds")
                downloaded = await asyncio.wait_for(
                    self._extractor.download_all(
                        parsed.original_url,
                        platform=parsed.platform,
                        quality=quality,
                        on_progress=on_progress,
                    ),
                    timeout=timeout or None,
                )
            except TimeoutError as exc:
                await self._record_finish(
                    download_id=download,
                    status=DownloadStatus.FAILED,
                    error_key="error.job_timeout",
                    started=started,
                )
                logger.warning(
                    "download_timeout",
                    timeout=timeout,
                    original_url=parsed.original_url,
                )
                raise JobTimeoutError(
                    "yuklash vaqt chegarasidan oshdi", url=parsed.original_url
                ) from exc
            except Exception as exc:
                await self._record_finish(
                    download_id=download,
                    status=DownloadStatus.FAILED,
                    error_key=getattr(exc, "message_key", "error.unknown"),
                    error_detail=_error_detail(exc),
                    started=started,
                )
                raise

        if trim is not None:
            downloaded = await self._trim_all(downloaded, trim, download_id=download)

        await self._consume_quota(tg_id, is_pro=is_pro, download_id=download, started=started)
        total_size = sum(f.size for f in downloaded)
        await self._record_finish(
            download_id=download,
            status=DownloadStatus.DONE,
            size=total_size,
            from_cache=False,
            started=started,
        )

        return DownloadBatch(
            download_id=download,
            from_cache=False,
            items=[
                DownloadResult(
                    download_id=download,
                    from_cache=False,
                    file_id=None,
                    file_path=item.path,
                    title=item.title,
                    size=item.size,
                    duration_s=item.duration_s,
                    media_type=_media_type(item),
                    item_index=index,
                    width=item.width,
                    height=item.height,
                    cover_path=item.cover_path,
                    uploader=item.uploader,
                    uploader_id=item.uploader_id,
                    view_count=item.view_count,
                    thumbnail_url=item.thumbnail_url,
                    description=item.description,
                    like_count=item.like_count,
                    comment_count=item.comment_count,
                    authors=item.authors,
                    subtitle_paths=item.subtitle_paths,
                    cacheable=trim is None and parsed.cacheable,
                )
                for index, item in enumerate(downloaded)
            ],
        )

    async def _consume_quota(
        self, tg_id: int, *, is_pro: bool, download_id: int, started: datetime
    ) -> None:
        """Kunlik hisoblagichni oshiradi; limitga urilsa yozuvni yopadi.

        Yozuvni yopish SHART. Usiz limitga urilgan so'rov bazada `running`
        bo'lib qolardi — na `done`, na `failed` — ya'ni admin
        statistikasida umuman ko'rinmasdi. 2026-09-10 jonli sinovda aynan
        shunday qator topildi.

        Limit `prepare()` da ham tekshiriladi, lekin gate va sifat tanlash
        so'rovni to'xtatib turadi: tekshiruv bilan sarflash orasida vaqt
        o'tadi va hisoblagich o'zgarishi mumkin. Shuning uchun bu yerdagi
        ikkinchi tekshiruv ortiqcha emas.
        """
        try:
            await self._limits.consume_daily(
                tg_id, is_pro=is_pro, bonus=await self._referral_bonus(tg_id, is_pro=is_pro)
            )
        except DailyLimitReachedError:
            await self._record_finish(
                download_id=download_id,
                status=DownloadStatus.FAILED,
                error_key="error.daily_limit",
                started=started,
            )
            raise

    async def _trim_all(
        self, files: list[DownloadedFile], span: TimeRange, *, download_id: int
    ) -> list[DownloadedFile]:
        """Yuklangan fayllarni berilgan oraliqda kesadi.

        Rasm kesilmaydi va karuselda faqat video elementlari kesiladi:
        bitta oraliqni butun karuselga qo'llash mantiqiy emas, lekin
        aralash postda videoni kesib, rasmni butun qoldirish kutilgan
        natija beradi.

        Kesish yiqilsa yuklash BUZILMAYDI — asl fayl yuboriladi. Kesish
        qo'shimcha imkoniyat, uning ustida butun natijani yo'qotish
        nomutanosib bo'lardi.
        """
        accurate = await self._settings.get_bool("downloader.trim_accurate")
        preset = await self._settings.get_str("downloader.trim_preset")

        result: list[DownloadedFile] = []
        for item in files:
            if item.is_photo:
                result.append(item)
                continue
            destination = item.path.with_name(f"{item.path.stem}-kesilgan{item.path.suffix}")
            try:
                path = await trim_media(
                    TrimRequest(
                        source=item.path,
                        destination=destination,
                        start_s=span.start_s,
                        end_s=span.end_s,
                    ),
                    accurate=accurate,
                    preset=preset,
                )
            except MediaToolError as exc:
                logger.warning(
                    "trim_failed_sending_original",
                    download_id=download_id,
                    error=str(exc),
                )
                result.append(item)
                continue
            item.path.unlink(missing_ok=True)
            # Subtitle tashlanadi: uning vaqt belgilari asl videoga tegishli,
            # kesilgan bo'lakda esa hammasi siljigan bo'lardi.
            for subtitle in item.subtitle_paths:
                subtitle.unlink(missing_ok=True)
            result.append(replace(item, path=path, size=path.stat().st_size, subtitle_paths=[]))
        return result

    async def remember_file_id(
        self,
        *,
        download_id: int,
        parsed: ParsedUrl,
        quality: str,
        file_id: str,
        file_unique_id: str | None,
        file_size: int | None,
        media_type: str,
        title: str | None,
        is_paid: bool = False,
        duration_s: int | None,
        item_index: int = 0,
        uploader: str | None = None,
        uploader_id: str | None = None,
        thumbnail_url: str | None = None,
        view_count: int | None = None,
        description: str | None = None,
        like_count: int | None = None,
        comment_count: int | None = None,
        authors: tuple[str, ...] = (),
    ) -> None:
        """Telegram bergan `file_id` ni keshga yozadi.

        Bu yuborishdan **keyin** chaqiriladi: `file_id` faqat fayl Telegram
        serverida paydo bo'lgandan keyin mavjud bo'ladi.
        """
        await self._cache.store(
            platform=parsed.platform,
            media_id=parsed.media_id,
            quality=quality,
            item_index=item_index,
            is_paid=is_paid,
            file_id=file_id,
            file_unique_id=file_unique_id,
            file_size=file_size,
            media_type=media_type,
            title=title,
            duration_s=duration_s,
            uploader=uploader,
            uploader_id=uploader_id,
            thumbnail_url=thumbnail_url,
            view_count=view_count,
            description=description,
            like_count=like_count,
            comment_count=comment_count,
            authors=authors,
        )
        if item_index == 0:
            async with session_scope(self._session_factory) as session:
                row = await session.get(Download, download_id)
                if row is not None:
                    row.file_id = file_id

    async def history_titles(self, rows: Sequence[Download]) -> dict[str, str]:
        """Tarix yozuvlari uchun sarlavhalar.

        `downloads` jadvalida sarlavha yo'q — u keshda. Bu yerda keshdan
        o'qiladi, lekin `lookup()` orqali emas: u hit hisoblagichini oshiradi
        va tarixni ochish sun'iy ravishda kesh statistikasini buzardi.

        Kesh tozalangan bo'lsa yozuv qaytmaydi va chaqiruvchi `media_id` ga
        qaytadi — tarix baribir ko'rsatiladi.
        """
        if not rows:
            return {}

        keys = {(row.platform, row.media_id) for row in rows}
        async with self._session_factory() as session:
            found = (
                await session.execute(
                    select(MediaCache.media_id, MediaCache.title).where(
                        MediaCache.item_index == 0,
                        tuple_(MediaCache.platform, MediaCache.media_id).in_(keys),
                    )
                )
            ).all()
        return {media_id: title for media_id, title in found if title}

    async def history(
        self, user_db_id: int, *, limit: int | None = None, offset: int = 0
    ) -> HistoryPage:
        """Foydalanuvchining muvaffaqiyatli yuklashlari (eng yangisi birinchi).

        Bir xil media va sifat bir marta ko'rinadi. Kesh urilishi ham yangi
        yozuv yaratadi, shuning uchun bitta videoni ikki marta so'ragan odam
        tarixda uni ikki marta ko'rardi — ro'yxat foydali bo'lish o'rniga
        takrorga to'lardi. Eng yangi yozuv qoladi: qayta yuklash tugmasi
        o'sha yozuvga ishora qiladi.

        **Takrorlar bazada emas, shu yerda yig'iladi.** Ilgari bu
        `GROUP BY platform, media_id, quality` bilan qilinardi va vaqtinchalik
        jadval bilan filesort talab qilardi: 100 000 yuklashli foydalanuvchida
        `EXPLAIN` `type=ALL` berardi va sahifa **608 ms** ochilardi
        (2026-09-10, miqyos.md). Indeks bo'yicha o'qib Python'da yig'ish
        `ix_downloads_user_created` ni to'liq ishlatadi.

        Takrorlar sahifani kamaytirmasligi uchun kerakligidan ko'proq qator
        so'raladi; yetmasa oyna ikkilantiriladi.
        """
        page_size = limit or await self._settings.get_int("ui.history_page_size")
        # Bitta ortiq: shu qator bo'lsa — keyingi sahifa bor.
        need = max(0, offset) + page_size + 1
        fetch = need * _HISTORY_OVERFETCH
        seen: set[tuple[str, str, str]] = set()
        picked: list[Download] = []

        async with self._session_factory() as session:
            while True:
                rows = (
                    (
                        await session.execute(
                            select(Download)
                            .where(
                                Download.user_id == user_db_id,
                                Download.status == DownloadStatus.DONE,
                            )
                            .order_by(Download.created_at.desc(), Download.id.desc())
                            .limit(fetch)
                        )
                    )
                    .scalars()
                    .all()
                )
                seen.clear()
                picked.clear()
                for row in rows:
                    key = (row.platform, row.media_id, row.quality)
                    if key in seen:
                        continue
                    seen.add(key)
                    picked.append(row)
                    if len(picked) >= need:
                        break
                # Sahifa to'ldi, bazada boshqa yozuv qolmadi, yoki oyna
                # chegarasiga yetdi.
                if len(picked) >= need or len(rows) < fetch or fetch >= _HISTORY_MAX_FETCH:
                    break
                fetch = min(fetch * 2, _HISTORY_MAX_FETCH)
        window = picked[max(0, offset) :]
        return HistoryPage(rows=window[:page_size], has_more=len(window) > page_size)

    async def download_by_id(self, download_id: int, *, user_db_id: int) -> Download | None:
        """Yozuvni identifikator bo'yicha qaytaradi, faqat egasiga.

        Boshqa foydalanuvchining tarixiga kirib bo'lmasligi uchun `user_db_id`
        shart: yozuv boshqa birovga tegishli bo'lsa `None` qaytadi.
        """
        async with self._session_factory() as session:
            row = await session.get(Download, download_id)
        if row is None or row.user_id != user_db_id:
            return None
        return row

    # ------------------------------------------------------------------ ichki

    async def _record_start(self, *, user_db_id: int, parsed: ParsedUrl, quality: str) -> int:
        async with session_scope(self._session_factory) as session:
            row = Download(
                user_id=user_db_id,
                platform=parsed.platform,
                media_id=parsed.media_id,
                source_url=parsed.original_url,
                quality=quality,
                status=DownloadStatus.RUNNING,
            )
            session.add(row)
            await session.flush()
            return int(row.id)

    async def mark_undelivered(self, download_id: int, *, error_key: str) -> None:
        """Yuklab olingan, lekin yetkazilmagan faylni belgilaydi.

        `execute()` yozuvni `done` qiladi — fayl tayyor bo'lgani uchun.
        Yuborish esa handler'da, keyin bo'ladi; u yiqilsa yozuv `done`
        bo'lib qolardi va panel odam olmagan faylni muvaffaqiyat deb
        sanardi. 2026-09-10 da shu aniqlandi.
        """
        async with session_scope(self._session_factory) as session:
            row = await session.get(Download, download_id)
            if row is not None and row.status == DownloadStatus.DONE:
                row.status = DownloadStatus.UNDELIVERED
                row.error_key = error_key

    async def recent_failures(self, *, limit: int) -> list[tuple[str, str]]:
        """Oxirgi nosozliklar: `(platforma, xom sabab)`.

        Admin panelida `error_key` bo'yicha yig'ma son bor, lekin u faqat
        toifani aytadi. Bu yerda XOM sabab qaytariladi — "extract_failed 14"
        ni "yt-dlp nima degani" ga aylantiradigan yagona narsa.

        `limit` da standart qiymat ATAYLAB yo'q: u `ui.recent_failures`
        sozlamasidan keladi, koddan emas.

        `ix_downloads_status_created` indeksi bo'yicha o'qiladi va
        `limit` bilan chegaralanadi: jadval 30M qatorga yetganda ham
        sahifa boshidan ortig'i o'qilmasin.
        """
        async with self._session_factory() as session:
            rows = await session.execute(
                select(Download.platform, Download.error_detail)
                .where(
                    Download.status == DownloadStatus.FAILED,
                    Download.error_detail.is_not(None),
                )
                .order_by(Download.created_at.desc())
                .limit(limit)
            )
            return [(platform, detail) for platform, detail in rows if detail]

    async def _record_finish(
        self,
        *,
        download_id: int,
        status: str,
        started: datetime,
        file_id: str | None = None,
        size: int | None = None,
        from_cache: bool = False,
        error_key: str | None = None,
        error_detail: str | None = None,
    ) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(Download, download_id)
            if row is None:  # pragma: no cover — yozuv shu yerda yaratilgan
                return
            row.status = status
            row.file_id = file_id
            row.file_size = size
            row.from_cache = from_cache
            row.error_key = error_key
            row.error_detail = error_detail
            row.finished_at = datetime.now(UTC)
            row.duration_ms = int((datetime.now(UTC) - started).total_seconds() * 1000)


__all__ = [
    "DownloadBatch",
    "DownloadResult",
    "DownloadService",
    "Outcome",
    "PreparedRequest",
    "UnsupportedUrlError",
]
