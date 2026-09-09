"""1M foydalanuvchili sinov bazasini yig'adi.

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
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

env = pathlib.Path("/home/nsn/Telegram/tezsaver/.env").read_text()
URL = re.sub(
    r"/[^/]+$",
    "/tezsaver_scale",
    next(x.split("=", 1)[1] for x in env.splitlines() if x.startswith("DB_URL=")),
)

STEPS = [
    (
        "raqamlar",
        [
            "DROP TABLE IF EXISTS nums",
            "CREATE TABLE nums (n INT PRIMARY KEY)",
            """INSERT INTO nums (n) WITH RECURSIVE seq(n) AS
        (SELECT 1 UNION ALL SELECT n+1 FROM seq WHERE n < 4000000) SELECT n FROM seq""",
        ],
    ),
    (
        "users",
        [
            """INSERT INTO users (tg_id, username, full_name, language, client_language,
                      preferred_quality, is_blocked, ads_opt_out, created_at, updated_at)
        SELECT 100000000+n, CONCAT('user',n), CONCAT('Foydalanuvchi ',n),
               ELT(1+(n%4),'uz','ru','en','tg'), ELT(1+(n%3),'uz','ru-RU','en'),
               IF(n%5=0,'720p',NULL), n%50=0, n%20=0,
               NOW() - INTERVAL (n%400) DAY, NOW()
        FROM nums WHERE n <= 1000000"""
        ],
    ),
    (
        "downloads",
        [
            """INSERT INTO downloads (user_id, platform, media_id, source_url, quality,
                          status, file_size, from_cache, created_at, updated_at)
        SELECT (SELECT MIN(id) FROM users) + (n%1000000),
               ELT(1+(n%5),'youtube','instagram','tiktok','vk','facebook'),
               CONCAT('media',n%200000), CONCAT('https://x/',n%200000),
               ELT(1+(n%4),'360p','720p','1080p','audio'), 'done',
               1000000+(n%50000000), n%4=0,
               NOW() - INTERVAL (n%90) DAY, NOW()
        FROM nums WHERE n <= 3000000"""
        ],
    ),
    (
        "media_cache",
        [
            """INSERT INTO media_cache (platform, media_id, quality, item_index, is_paid,
                            file_id, file_size, media_type, title, hits, last_used_at,
                            created_at, updated_at)
        SELECT ELT(1+(n%5),'youtube','instagram','tiktok','vk','facebook'),
               CONCAT('media',n), '720p', 0, 0, CONCAT('FILEID',n), 5000000, 'video',
               CONCAT('Video ',n), n%100, NOW(), NOW(), NOW()
        FROM nums WHERE n <= 200000"""
        ],
    ),
]


async def main() -> None:
    e = create_async_engine(URL, pool_pre_ping=True)
    for name, stmts in STEPS:
        t0 = time.time()
        async with e.begin() as c:
            await c.execute(text("SET SESSION cte_max_recursion_depth = 5000000"))
            for sql in stmts:
                await c.execute(text(sql))
        print(f"{name}: {time.time() - t0:.0f}s", flush=True)
    async with e.connect() as c:
        # Jadval nomlari shu yerda qattiq yozilgan, tashqaridan kelmaydi.
        for t in ("users", "downloads", "media_cache"):
            n = (await c.execute(text(f"SELECT COUNT(*) FROM {t}"))).scalar()  # noqa: S608
            print(f"  {t}: {n:,}")
    await e.dispose()


asyncio.run(main())
