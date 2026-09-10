"""Miqyos sinovi uchun bazani bosqichma-bosqich to'ldiradi.

Ishlatish:
    sudo mysql -e "CREATE DATABASE tezsaver_scale CHARACTER SET utf8mb4;
                   GRANT ALL ON tezsaver_scale.* TO 'tezsaver'@'localhost';"
    DB_URL=...tezsaver_scale alembic upgrade head   # Alembic FAQAT DB_URL ni o'qiydi
    python scripts/scale_seed.py 10000000 30000000    # foydalanuvchi, yuklash

To'liq nishon (10M foydalanuvchi + 100M noyob fayl) bu mashinaga
**sig'maydi**: o'lchangan qator narxi 154/187/265 bayt, ya'ni ~59 GB,
bo'sh joy esa 50 GB. Shuning uchun bosqichlar bo'yicha o'lchab,
egri chiziq orqali ekstrapolyatsiya qilinadi — `scripts/scale_bench.py`.

Natijalar va xulosalar: docs/10-operations/miqyos.md
"""

from __future__ import annotations

import asyncio
import pathlib
import re
import shutil
import sys
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

env = pathlib.Path("/home/nsn/Telegram/tezsaver/.env").read_text()
URL = re.sub(
    r"/[^/]+$",
    "/tezsaver_scale",
    next(x.split("=", 1)[1] for x in env.splitlines() if x.startswith("DB_URL=")).strip(),
)

BATCH = 1_048_576  # nums jadvalining o'lchami; bir tranzaksiya shuncha qator
MIN_FREE_GB = 12.0  # shu chegaradan pastga tushsa to'xtaydi — jonli bot ham shu diskda

# Bitta foydalanuvchida ko'p yuklash bo'lgan holat: tarix sahifasi va
# `history_count()` aynan shunda buziladi, o'rtacha foydalanuvchida emas.
HEAVY_USER_ROWS = 100_000


def free_gb() -> float:
    """Baza turgan bo'limdagi bo'sh joy."""
    return shutil.disk_usage("/var/lib/mysql").free / 1024**3


async def _count(engine: AsyncEngine, table: str) -> int:
    async with engine.connect() as c:
        # Jadval nomi shu modulda qattiq yozilgan, tashqaridan kelmaydi.
        return int((await c.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar() or 0)  # noqa: S608


async def _nums(engine: AsyncEngine) -> None:
    """1..BATCH oralig'idagi raqamlar jadvali (ikkilantirish orqali — CTE'dan tez)."""
    async with engine.begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS nums"))
        await c.execute(text("CREATE TABLE nums (n BIGINT PRIMARY KEY)"))
        await c.execute(text("INSERT INTO nums VALUES (1)"))
    for _ in range(20):
        async with engine.begin() as c:
            await c.execute(text("INSERT INTO nums SELECT n + (SELECT MAX(n) FROM nums) FROM nums"))


async def _uid_map(engine: AsyncEngine) -> None:
    """`rn -> users.id` zich jadvali: avtoinkrement bo'shliqlarini yopadi."""
    async with engine.begin() as c:
        await c.execute(text("DROP TABLE IF EXISTS uid_map"))
        await c.execute(text("CREATE TABLE uid_map (rn BIGINT PRIMARY KEY, uid BIGINT NOT NULL)"))
        await c.execute(
            text(
                "INSERT INTO uid_map (rn, uid) "
                "SELECT ROW_NUMBER() OVER (ORDER BY id), id FROM users"
            )
        )


async def _fill(engine: AsyncEngine, table: str, target: int, sql: str) -> None:
    """`table` ni `target` gacha BATCH bo'laklarda to'ldiradi."""
    have = await _count(engine, table)
    if have >= target:
        print(f"{table}: {have:,} — nishon bajarilgan")
        return
    t0 = time.time()
    while have < target:
        if free_gb() < MIN_FREE_GB:
            print(f"!! {table}: disk chegarasi ({free_gb():.1f} GB), {have:,} qatorda to'xtadi")
            return
        chunk = min(BATCH, target - have)
        async with engine.begin() as c:
            await c.execute(text(sql), {"off": have, "lim": chunk})
        have += chunk
        print(
            f"   {table}: {have:>12,}  ({time.time() - t0:5.0f}s, disk {free_gb():.0f} GB)",
            flush=True,
        )
    print(f"{table}: {have:,} qator, {time.time() - t0:.0f}s")


async def main() -> None:
    users_target = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000_000
    dl_target = int(sys.argv[2]) if len(sys.argv) > 2 else 30_000_000
    cache_target = int(sys.argv[3]) if len(sys.argv) > 3 else dl_target

    engine = create_async_engine(URL, pool_pre_ping=True)
    print(f"boshlanishida bo'sh disk: {free_gb():.0f} GB")
    await _nums(engine)

    await _fill(
        engine,
        "users",
        users_target,
        """INSERT INTO users (tg_id, username, full_name, language, client_language,
                preferred_quality, is_blocked, ads_opt_out, last_seen_at, created_at, updated_at)
           SELECT 100000000+:off+n, CONCAT('user',:off+n), CONCAT('Foydalanuvchi ',:off+n),
                  ELT(1+((:off+n)%4),'uz','ru','en','tg'),
                  ELT(1+((:off+n)%3),'uz','ru-RU','en'),
                  IF((:off+n)%5=0,'720p',NULL), (:off+n)%50=0, (:off+n)%20=0,
                  NOW() - INTERVAL ((:off+n)%60) DAY,
                  NOW() - INTERVAL ((:off+n)%400) DAY, NOW()
           FROM nums WHERE n <= :lim""",
    )

    async with engine.connect() as c:
        base = int((await c.execute(text("SELECT MIN(id) FROM users"))).scalar() or 1)
        top = int((await c.execute(text("SELECT MAX(id) FROM users"))).scalar() or 1)
        users_now = await _count(engine, "users")
    print(
        f"users id: {base:,}..{top:,}, jami {users_now:,} (bo'shliq {top - base + 1 - users_now:,})"
    )

    # `innodb_autoinc_lock_mode = 2` bulk INSERT'da avtoinkrementni bloklarga
    # bo'lib beradi va oralarida bo'shliq qoldiradi — 10M qatorda 589 671 ta.
    # `MIN(id) + (n % COUNT)` shuning uchun mavjud bo'lmagan id'ga tushadi va
    # `downloads` FK'si yiqiladi. Zich `rn -> uid` jadvali buni yopadi.
    await _uid_map(engine)

    await _fill(
        engine,
        "media_cache",
        cache_target,
        """INSERT INTO media_cache (platform, media_id, quality, item_index, is_paid,
                file_id, file_size, media_type, title, hits, last_used_at, created_at, updated_at)
           SELECT ELT(1+((:off+n)%5),'youtube','instagram','tiktok','vk','facebook'),
                  CONCAT('media',:off+n), ELT(1+((:off+n)%4),'360p','720p','1080p','audio'), 0, 0,
                  CONCAT('BAACAgIAAxkBAAI', LPAD(:off+n,12,'0'), 'ZmVfaWQ'),
                  5000000+((:off+n)%40000000), 'video', CONCAT('Video sarlavhasi ',:off+n),
                  (:off+n)%100,
                  NOW() - INTERVAL ((:off+n)%120) DAY,
                  NOW() - INTERVAL ((:off+n)%120) DAY, NOW()
           FROM nums WHERE n <= :lim""",
    )

    # Yuklashlarning 95% i `done`, qolgani xato/yetkazilmagan — panel aynan
    # shu taqsimotni sanaydi.
    await _fill(
        engine,
        "downloads",
        dl_target,
        f"""INSERT INTO downloads (user_id, platform, media_id, source_url, quality,
                status, error_key, file_size, from_cache, created_at, updated_at)
           SELECT m.uid,
                  ELT(1+((:off+n)%5),'youtube','instagram','tiktok','vk','facebook'),
                  CONCAT('media',:off+n),
                  CONCAT('https://www.youtube.com/watch?v=media',:off+n),
                  ELT(1+((:off+n)%4),'360p','720p','1080p','audio'),
                  ELT(1+IF((:off+n)%20=0,(:off+n)%3,0),'done','failed','undelivered'),
                  IF((:off+n)%20=0,ELT(1+((:off+n)%3),'error.network',
                     'error.unsupported','error.too_large'),NULL),
                  1000000+((:off+n)%50000000), (:off+n)%4=0,
                  NOW() - INTERVAL ((:off+n)%90) DAY, NOW()
           FROM nums
           JOIN uid_map m ON m.rn = 1 + ((:off+n) % {max(users_now, 1)})
           WHERE n <= :lim""",  # noqa: S608
    )

    # Og'ir foydalanuvchi: bitta odamda HEAVY_USER_ROWS ta yuklash.
    async with engine.connect() as c:
        heavy_have = int(
            (
                await c.execute(
                    text("SELECT COUNT(*) FROM downloads WHERE user_id = :u"), {"u": base}
                )
            ).scalar()
            or 0
        )
    if heavy_have < HEAVY_USER_ROWS and free_gb() >= MIN_FREE_GB:
        t0 = time.time()
        async with engine.begin() as c:
            await c.execute(
                text(
                    f"""INSERT INTO downloads (user_id, platform, media_id, source_url, quality,
                        status, file_size, from_cache, created_at, updated_at)
                    SELECT {base}, ELT(1+(n%5),'youtube','instagram','tiktok','vk','facebook'),
                        CONCAT('heavy',n), CONCAT('https://x/heavy',n),
                        ELT(1+(n%4),'360p','720p','1080p','audio'), 'done',
                        1000000+(n%50000000), n%4=0,
                        NOW() - INTERVAL (n%700) DAY, NOW()
                    FROM nums WHERE n <= :lim"""  # noqa: S608
                ),
                {"lim": HEAVY_USER_ROWS - heavy_have},
            )
        print(f"og'ir foydalanuvchi ({base}): {HEAVY_USER_ROWS:,} yuklash, {time.time() - t0:.0f}s")

    async with engine.connect() as c:
        await c.execute(text("ANALYZE TABLE users, downloads, media_cache"))
        rows = (
            await c.execute(
                text(
                    """SELECT table_name, table_rows,
                          ROUND((data_length+index_length)/1024/1024/1024,2)
                       FROM information_schema.tables WHERE table_schema='tezsaver_scale'
                       ORDER BY 3 DESC LIMIT 5"""
                )
            )
        ).all()
    print()
    for t, r, gb in rows:
        print(f"  {t:16} {r:>14,} qator  {gb:>6} GB")
    print(f"bo'sh disk: {free_gb():.0f} GB")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
