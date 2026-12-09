"""`python -m app.maintenance` — kunlik tozalashning kirish nuqtasi.

Skript `tezsaver-maintenance.timer` orqali kuniga bir marta ishlaydi.
U jimgina yiqilsa uchta va'da buziladi: chop etilgan maxfiylik
siyosatidagi "cheklar o'chiriladi", `cache.ttl_days` sozlamasi va admin
panelidagi raqamlar (`stats_snapshot`). 2026-09-10 da bu funksiyalarni
HECH KIM chaqirmagani aniqlangan edi — endi chaqiruvchining o'zi ham
sinaladi.
"""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import maintenance
from app.models.stats import StatsSnapshot
from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.model import MediaCache
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService
from app.shared.config.settings import BootstrapSettings, ConfigurationError
from app.shared.core.db import create_all, make_engine, make_session_factory

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


@pytest.fixture
async def maintenance_db(
    bootstrap_settings: BootstrapSettings, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Skriptni test bazasiga qaratadi.

    Telegram kerak emas: skript ataylab konteyner qurmaydi, faqat bazaga
    tegadi — shuning uchun u tarmoqdan mustaqil.
    """
    engine = make_engine(bootstrap_settings.DB_URL)
    await create_all(engine)
    bootstrap_settings.download_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(maintenance, "get_settings", lambda: bootstrap_settings)
    try:
        yield make_session_factory(engine)
    finally:
        await engine.dispose()


async def _age_cache_row(factory: async_sessionmaker[AsyncSession], *, days: int) -> None:
    """Kesh yozuvini orqaga suradi — muddati o'tgan holatga keltiradi."""
    old = datetime.now(UTC) - timedelta(days=days)
    async with factory() as session:
        await session.execute(update(MediaCache).values(last_used_at=old, created_at=old))
        await session.commit()


class TestMaintenanceRun:
    async def test_expired_cache_rows_are_removed(
        self, maintenance_db: async_sessionmaker[AsyncSession]
    ) -> None:
        settings = SettingsService(maintenance_db)
        await settings.set("cache.ttl_days", 30)
        await CacheService(maintenance_db, settings).store(
            platform="youtube", media_id="OLD", quality="720p", file_id="F-OLD"
        )
        await _age_cache_row(maintenance_db, days=90)

        await maintenance.run()

        async with maintenance_db() as session:
            assert (await session.execute(select(MediaCache))).scalars().all() == []

    async def test_fresh_cache_rows_survive(
        self, maintenance_db: async_sessionmaker[AsyncSession]
    ) -> None:
        """Tozalash faol keshni yeb qo'ymasligi kerak."""
        settings = SettingsService(maintenance_db)
        await settings.set("cache.ttl_days", 30)
        await CacheService(maintenance_db, settings).store(
            platform="youtube", media_id="NEW", quality="720p", file_id="F-NEW"
        )

        await maintenance.run()

        async with maintenance_db() as session:
            rows = (await session.execute(select(MediaCache))).scalars().all()
        assert [row.file_id for row in rows] == ["F-NEW"]

    async def test_leftover_download_is_swept(
        self,
        maintenance_db: async_sessionmaker[AsyncSession],
        bootstrap_settings: BootstrapSettings,
    ) -> None:
        """Uzilgan yuklashdan qolgan fayl restartsiz ham o'chirilishi kerak."""
        stale = bootstrap_settings.download_dir / "yarim.mp4"
        stale.write_bytes(b"yarim yuklangan")
        old = time.time() - 12 * 3600
        os.utime(stale, (old, old))

        await maintenance.run()

        assert not stale.exists()

    async def test_panel_numbers_are_precomputed(
        self, maintenance_db: async_sessionmaker[AsyncSession]
    ) -> None:
        """Panel jonli hisoblasa 30M yuklashda 133 soniya oladi — shuning uchun snapshot."""
        settings = SettingsService(maintenance_db)
        await UserService(maintenance_db, settings).get_or_create(700_601)

        await maintenance.run()

        async with maintenance_db() as session:
            snapshot = (await session.execute(select(StatsSnapshot))).scalars().first()
        assert snapshot is not None, "stats_snapshot yozilmadi"
        assert snapshot.payload["users_total"] == 1


class TestMaintenanceCli:
    def test_broken_configuration_exits_with_1(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def explode() -> BootstrapSettings:
            raise ConfigurationError("DB_URL yo'q")

        monkeypatch.setattr(maintenance, "get_settings", explode)
        assert maintenance.main() == 1

    def test_a_clean_run_exits_with_0(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def nothing() -> None:
            return None

        monkeypatch.setattr(maintenance, "run", nothing)
        assert maintenance.main() == 0


def test_download_dir_is_inside_data_dir(bootstrap_settings: BootstrapSettings) -> None:
    """Skript `bootstrap.download_dir` ga tayanadi — yo'l kutilgan joyda bo'lsin."""
    assert isinstance(bootstrap_settings.download_dir, Path)
    assert bootstrap_settings.DATA_DIR in bootstrap_settings.download_dir.parents
