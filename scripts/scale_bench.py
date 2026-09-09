"""Issiq so'rovlarni miqyosda o'lchaydi.

Ishlatish:
    sudo mysql -e "CREATE DATABASE tezsaver_scale CHARACTER SET utf8mb4;
                   GRANT ALL ON tezsaver_scale.* TO 'tezsaver'@'localhost';"
    DB_URL=...tezsaver_scale DB_SYNC_URL=...tezsaver_scale alembic upgrade head
    python scripts/scale_seed.py && python scripts/scale_bench.py

Natijalar va xulosalar: docs/10-operations/miqyos.md
"""

import asyncio
import pathlib
import re
import statistics
import sys
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, "/home/nsn/Telegram/tezsaver")
from app.services.cache_service import CacheService
from app.services.download_service import DownloadService
from app.services.settings_service import SettingsService
from app.services.user_service import UserService

env = pathlib.Path("/home/nsn/Telegram/tezsaver/.env").read_text()
URL = re.sub(
    r"/[^/]+$",
    "/tezsaver_scale",
    next(x.split("=", 1)[1] for x in env.splitlines() if x.startswith("DB_URL=")),
)


async def timed(label: str, fn, n: int = 20) -> None:
    times = []
    for i in range(n):
        t0 = time.perf_counter()
        await fn(i)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    print(
        f"  {label:38} o'rtacha {statistics.mean(times):7.1f} ms   "
        f"p95 {times[int(len(times) * 0.95) - 1]:7.1f} ms   max {times[-1]:7.1f} ms"
    )


async def main() -> None:
    e = create_async_engine(URL, pool_size=10, max_overflow=20)
    sf = async_sessionmaker(e, expire_on_commit=False)
    settings = SettingsService(sf)
    users = UserService(sf, settings)
    cache = CacheService(sf, settings)
    downloads = DownloadService(
        session_factory=sf,
        settings=settings,
        limits=None,  # type: ignore[arg-type]
        gate=None,
        cache=cache,
        extractor=None,  # type: ignore[arg-type]
    )

    async with e.connect() as c:
        base = (await c.execute(text("SELECT MIN(id) FROM users"))).scalar()
        tg0 = (await c.execute(text("SELECT MIN(tg_id) FROM users"))).scalar()

    print("═══ ISSIQ SO'ROVLAR (1M foydalanuvchi, 3M yuklash) ═══")
    await timed(
        "get_or_create (har yangilanishda)",
        lambda i: users.get_or_create(tg0 + i * 7919, username=f"u{i}"),
    )
    await timed(
        "media_cache lookup (har yuklashda)",
        lambda i: cache.lookup("youtube", f"media{i * 13}", "720p"),
    )
    await timed("history() — 1-sahifa", lambda i: downloads.history(base + i * 977))
    await timed("history_count()", lambda i: downloads.history_count(base + i * 977))
    await timed("language_counts() — reklama paneli", lambda i: users.language_counts(), n=3)
    await e.dispose()


asyncio.run(main())
