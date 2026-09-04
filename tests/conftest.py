"""Testlar uchun umumiy fixture'lar."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

import pytest

from app.config.settings import BootstrapSettings, get_settings

# Testlar ishlab chiquvchining haqiqiy `.env` fayliga yoki qobiq (shell)
# o'zgaruvchilariga bog'liq bo'lmasligi kerak.
_ENV_PREFIXES = (
    "BOT_",
    "APP_ENV",
    "BOOTSTRAP_ADMIN_IDS",
    "DB_",
    "REDIS_URL",
    "DATA_DIR",
    "LOG_",
)


class SettingsFactory(Protocol):
    """`make_settings` fixture'ining chaqiruv imzosi."""

    def __call__(self, **overrides: Any) -> BootstrapSettings: ...


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Har bir testdan oldin loyihaga tegishli muhit o'zgaruvchilarini tozalaydi."""
    for key in list(os.environ):
        if key.startswith(_ENV_PREFIXES):
            monkeypatch.delenv(key, raising=False)

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def make_settings(tmp_path: Path) -> SettingsFactory:
    """`BootstrapSettings` obyektini vaqtinchalik papkalar bilan quradi.

    `_env_file=None` haqiqiy `.env` faylini o'qishni o'chiradi, shuning uchun
    testlar mashinadan mashinaga bir xil natija beradi.
    """

    def _factory(**overrides: Any) -> BootstrapSettings:
        defaults: dict[str, Any] = {
            "BOT_TOKEN": "123456:TEST-TOKEN",
            "DATA_DIR": tmp_path / "data",
            "LOG_FILE_PATH": tmp_path / "logs" / "bot.log",
        }
        defaults.update(overrides)
        return BootstrapSettings(_env_file=None, **defaults)

    return _factory


# ---------------------------------------------------------------------------
# Haqiqiy infratuzilma fixture'lari.
#
# Loyiha talabi: testlarda mock/stub ishlatilmaydi. Shu sababli bu yerda
# haqiqiy SQLite fayl bazasi va haqiqiy Redis serveri ishlatiladi.
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
import contextlib  # noqa: E402
from collections.abc import AsyncIterator, Awaitable, Callable  # noqa: E402

from redis.asyncio import Redis  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker  # noqa: E402

from app.core.db import create_all, make_engine, make_session_factory  # noqa: E402
from app.core.redis import make_redis, ping  # noqa: E402
from app.services.limit_service import LimitService  # noqa: E402
from app.services.settings_service import SettingsService  # noqa: E402

#: Testlar uchun Redis manzili. CI'da `TEST_REDIS_URL` orqali almashtiriladi.
TEST_REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:6399/15")


@pytest.fixture
async def db_engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """Har bir test uchun alohida, haqiqiy SQLite fayl bazasi."""
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    await create_all(engine)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessiya fabrikasi."""
    return make_session_factory(db_engine)


@pytest.fixture
async def redis_client() -> AsyncIterator[Redis]:
    """Haqiqiy Redis. Server yo'q bo'lsa test o'tkazib yuboriladi (soxta emas)."""
    client = make_redis(TEST_REDIS_URL)
    if not await ping(client):
        await client.aclose()
        pytest.skip(f"Redis mavjud emas: {TEST_REDIS_URL}")
    await client.flushdb()
    try:
        yield client
    finally:
        with contextlib.suppress(Exception):
            await client.flushdb()
        await client.aclose()


@pytest.fixture
async def settings_service(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[SettingsService]:
    """Redis'siz sozlamalar xizmati (bitta jarayon uchun yetarli)."""
    service = SettingsService(session_factory)
    yield service


@pytest.fixture
async def settings_service_with_redis(
    session_factory: async_sessionmaker[AsyncSession],
    redis_client: Redis,
) -> AsyncIterator[SettingsService]:
    """Redis pub/sub invalidatsiyasi yoqilgan sozlamalar xizmati."""
    service = SettingsService(session_factory, redis_client)
    await service.start_listener()
    try:
        yield service
    finally:
        await service.stop_listener()


@pytest.fixture
def anyio_backend() -> str:
    """`asyncio` backend (aiogram va SQLAlchemy shu bilan ishlaydi)."""
    return "asyncio"


ConditionFn = Callable[[], bool | Awaitable[bool]]


async def wait_for(
    condition: ConditionFn,
    *,
    limit: float = 2.0,
    interval: float = 0.02,
) -> bool:
    """Shart bajarilishini kutadi. Chaos va recovery testlarida ishlatiladi.

    Args:
        condition: har chaqiruvda `bool` qaytaruvchi (sinxron yoki async) funksiya.
        limit: maksimal kutish vaqti (soniya).
        interval: tekshiruvlar orasidagi interval.

    Returns:
        Shart bajarilgan bo'lsa `True`, vaqt tugasa `False`.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + limit
    while loop.time() < deadline:
        outcome = condition()
        result = await outcome if isinstance(outcome, Awaitable) else outcome
        if result:
            return True
        await asyncio.sleep(interval)
    return False


@pytest.fixture
async def limit_service(
    redis_client: Redis,
    settings_service: SettingsService,
) -> LimitService:
    """Haqiqiy Redis va haqiqiy sozlamalar bilan limit xizmati."""
    from app.services.limit_service import LimitService

    return LimitService(redis_client, settings_service)
