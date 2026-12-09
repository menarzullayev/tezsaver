"""Miqyosda issiq yo'llarni o'lchaydi — har xil holatlar bo'yicha.

Ishlatish:
    python scripts/scale_seed.py 10000000 30000000 30000000
    python scripts/scale_bench.py

Har o'lchov haqiqiy xizmat kodi bilan bajariladi (SQL qo'lda yozilmaydi),
shuning uchun natija botning o'zi qiladigan ishni ko'rsatadi. Sekin
so'rovlar `TIMEOUT_S` da uziladi: 10 soniyadan oshgani Telegram callback
javobiga baribir ulgurmaydi.

Natijalar va xulosalar: docs/10-operations/miqyos.md
"""

from __future__ import annotations

import asyncio
import pathlib
import re
import resource
import statistics
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, "/home/nsn/Telegram/tezsaver")

from app.modules.admin.infrastructure.overview_service import OverviewService
from app.modules.broadcast.infrastructure.pipeline.segment import (
    Segment,
    audience_count,
    audience_page,
)
from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.download_service import DownloadService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService

env = pathlib.Path("/home/nsn/Telegram/tezsaver/.env").read_text()
URL = re.sub(
    r"/[^/]+$",
    "/tezsaver_scale",
    next(x.split("=", 1)[1] for x in env.splitlines() if x.startswith("DB_URL=")).strip(),
)

#: Telegram callback javobini ~10 soniya kutadi; undan uzunini uzamiz.
TIMEOUT_S = 120.0


def rss_mb() -> float:
    """Jarayonning cho'qqi xotirasi."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


async def timed(label: str, fn: Callable[[int], Awaitable[Any]], n: int = 20) -> None:
    """`fn` ni `n` marta chaqiradi va taqsimotni chop etadi."""
    times: list[float] = []
    before = rss_mb()
    for i in range(n):
        t0 = time.perf_counter()
        try:
            await asyncio.wait_for(fn(i), timeout=TIMEOUT_S)
        except TimeoutError:
            print(f"  {label:44} TIMEOUT (>{TIMEOUT_S:.0f}s)")
            return
        except Exception as exc:  # o'lchov to'xtamasin
            print(f"  {label:44} XATO: {type(exc).__name__}: {exc}"[:120])
            return
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    grew = rss_mb() - before
    tail = f"  +{grew:.0f} MB" if grew > 5 else ""
    print(
        f"  {label:44} o'rt {statistics.mean(times):8.1f} ms   "
        f"p95 {times[int(len(times) * 0.95) - 1]:8.1f} ms   max {times[-1]:8.1f} ms{tail}"
    )


async def main() -> None:
    engine = create_async_engine(URL, pool_size=20, max_overflow=40)
    sf = async_sessionmaker(engine, expire_on_commit=False)
    settings = SettingsService(sf)
    users = UserService(sf, settings)
    cache = CacheService(sf, settings)
    overview = OverviewService(sf, settings)
    downloads = DownloadService(
        session_factory=sf,
        settings=settings,
        limits=None,  # type: ignore[arg-type]
        gate=None,  # type: ignore[arg-type]
        cache=cache,
        extractor=None,  # type: ignore[arg-type]
    )

    async with engine.connect() as c:
        base = int((await c.execute(text("SELECT MIN(id) FROM users"))).scalar() or 1)
        tg0 = int((await c.execute(text("SELECT MIN(tg_id) FROM users"))).scalar() or 1)
        n_users = int((await c.execute(text("SELECT COUNT(*) FROM users"))).scalar() or 0)
        n_dl = int((await c.execute(text("SELECT COUNT(*) FROM downloads"))).scalar() or 0)
        n_cache = int((await c.execute(text("SELECT COUNT(*) FROM media_cache"))).scalar() or 0)
        pool = int((await c.execute(text("SELECT @@innodb_buffer_pool_size"))).scalar() or 0)

    print(
        f"═══ {n_users:,} foydalanuvchi · {n_dl:,} yuklash · {n_cache:,} kesh · "
        f"buffer pool {pool / 1024**3:.0f} GB ═══\n"
    )

    print("A. Foydalanuvchi oqimi — HAR bir xabarda bajariladi")
    await timed("get_or_create — mavjud", lambda i: users.get_or_create(tg0 + i * 7919))
    await timed(
        "get_or_create — yangi (INSERT)",
        lambda i: users.get_or_create(9_000_000_000 + int(time.time()) * 100 + i),
    )

    print("\nB. Yuklash oqimi")
    await timed(
        "cache.lookup — topildi",
        lambda i: cache.lookup(
            ("youtube", "instagram", "tiktok", "vk", "facebook")[(i * 131 + 1) % 5],
            f"media{i * 131}",
            ("360p", "720p", "1080p", "audio")[(i * 131 + 1) % 4],
        ),
    )
    await timed(
        "cache.lookup — topilmadi",
        lambda i: cache.lookup("youtube", f"yoq-{i}-{time.time()}", "720p"),
    )
    await timed(
        "cache.store — yangi yozuv",
        lambda i: cache.store(
            platform="youtube",
            media_id=f"bench{time.time()}-{i}",
            quality="720p",
            file_id=f"BENCH{i}",
            file_size=5_000_000,
        ),
        n=10,
    )

    print("\nC. Tarix")
    await timed("history() — oddiy foydalanuvchi", lambda i: downloads.history(base + 1 + i * 977))
    await timed("history() — og'ir (100k yuklash)", lambda i: downloads.history(base), n=5)
    await timed("history_count() — og'ir", lambda i: downloads.history_count(base), n=5)
    await timed(
        "history() — chuqur sahifa (offset 5000)",
        lambda i: downloads.history(base, offset=5000),
        n=5,
    )

    print("\nD. Admin paneli")
    await timed("overview.collect() — /stats", lambda i: overview.collect(), n=1)
    await timed("cache.stats() — COUNT(*)", lambda i: cache.stats(), n=3)

    print("\nE. Reklama auditoriyasi")
    await timed("language_counts()", lambda i: users.language_counts(), n=3)

    async def count(seg: Segment) -> int:
        async with sf() as s:
            return await audience_count(s, seg)

    await timed("audience_count() — hamma", lambda i: count(Segment()), n=3)
    await timed("audience_count() — til=uz", lambda i: count(Segment(language="uz")), n=3)
    await timed(
        "audience_count() — platforma=youtube",
        lambda i: count(Segment(platform="youtube")),
        n=1,
    )
    await timed(
        "audience_count() — 7 kunda faol",
        lambda i: count(Segment(active_within_days=7)),
        n=1,
    )
    await timed(
        "audience_count() — havola bergan", lambda i: count(Segment(has_referrals=True)), n=1
    )

    async def page() -> int:
        async with sf() as s:
            return len(await audience_page(s, Segment(), size=1000))

    await timed("audience_page() — birinchi 1000", lambda i: page(), n=3)

    print("\nF. Tozalash")
    await timed("cache.purge_expired()", lambda i: cache.purge_expired(), n=1)

    print("\nG. Bir vaqtda (50 parallel yuklash oqimi)")
    t0 = time.perf_counter()

    async def one(i: int) -> None:
        await users.get_or_create(tg0 + i * 31)
        await cache.lookup("youtube", f"media{i * 5}", "720p")

    await asyncio.gather(*(one(i) for i in range(50)))
    dt = time.perf_counter() - t0
    print(f"  50 ta parallel oqim {dt * 1000:.0f} ms → ~{50 / dt:.0f} oqim/s")

    print(f"\nJarayon cho'qqi xotirasi: {rss_mb():.0f} MB")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
