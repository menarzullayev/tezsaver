"""Sozlamalar xizmati: baza, Redis va reyestr birga ishlaydimi?

Bu yerda soxta obyektlar yo'q — haqiqiy SQLite fayl bazasi va haqiqiy Redis
serveri ishlatiladi.
"""

from __future__ import annotations

import asyncio

import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.settings.domain.registry import REGISTRY, get_spec
from app.modules.settings.infrastructure.model import Setting
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import SettingNotRegisteredError, SettingValidationError
from tests.conftest import wait_for

pytestmark = pytest.mark.integration


class TestReadingDefaults:
    async def test_returns_registry_default_when_untouched(
        self, settings_service: SettingsService
    ) -> None:
        expected = get_spec("limits.free_daily_downloads").default
        assert await settings_service.get("limits.free_daily_downloads") == expected

    async def test_typed_accessors(self, settings_service: SettingsService) -> None:
        assert isinstance(await settings_service.get_int("gate.slots"), int)
        assert isinstance(await settings_service.get_bool("cache.enabled"), bool)
        assert isinstance(await settings_service.get_float("limits.rate_limit_seconds"), float)
        assert isinstance(await settings_service.get_str("ui.default_language"), str)
        assert isinstance(await settings_service.get_list("platforms.enabled"), list)

    async def test_unknown_key_raises(self, settings_service: SettingsService) -> None:
        with pytest.raises(SettingNotRegisteredError):
            await settings_service.get("yoq.kalit")

    async def test_all_registry_keys_are_readable(self, settings_service: SettingsService) -> None:
        """Har bir e'lon qilingan sozlama xatosiz o'qilishi kerak."""
        for key in REGISTRY:
            await settings_service.get(key)

    async def test_returned_list_is_isolated_from_registry(
        self, settings_service: SettingsService
    ) -> None:
        """Qaytgan ro'yxatni o'zgartirish keyingi o'qishga ta'sir qilmasin."""
        first = await settings_service.get_list("platforms.enabled")
        first.clear()
        second = await settings_service.get_list("platforms.enabled")
        assert second, "standart ro'yxat buzilib ketdi"


class TestWriting:
    async def test_set_changes_value(self, settings_service: SettingsService) -> None:
        await settings_service.set("limits.free_daily_downloads", 42)
        assert await settings_service.get("limits.free_daily_downloads") == 42

    async def test_set_accepts_string_form(self, settings_service: SettingsService) -> None:
        """Admin panel qiymatni matn sifatida yuboradi."""
        result = await settings_service.set("limits.free_daily_downloads", "42")
        assert result == 42
        assert await settings_service.get("limits.free_daily_downloads") == 42

    async def test_set_persists_to_database(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("gate.slots", 5, updated_by=777)
        async with session_factory() as session:
            row = (
                await session.execute(select(Setting).where(Setting.key == "gate.slots"))
            ).scalar_one()
        assert row.value == "5"
        assert row.updated_by == 777

    async def test_set_rejects_invalid_value(self, settings_service: SettingsService) -> None:
        with pytest.raises(SettingValidationError):
            await settings_service.set("gate.slots", 999)
        assert await settings_service.get("gate.slots") == get_spec("gate.slots").default

    async def test_set_rejects_unknown_key(self, settings_service: SettingsService) -> None:
        with pytest.raises(SettingNotRegisteredError):
            await settings_service.set("yoq.kalit", 1)

    async def test_update_existing_override(self, settings_service: SettingsService) -> None:
        await settings_service.set("gate.slots", 2)
        await settings_service.set("gate.slots", 4)
        assert await settings_service.get("gate.slots") == 4
        async with settings_service._session_factory() as session:
            rows = (await session.execute(select(Setting))).scalars().all()
        assert len(rows) == 1, "bitta kalit uchun bitta qator bo'lishi kerak"

    async def test_list_setting_round_trip(self, settings_service: SettingsService) -> None:
        await settings_service.set("platforms.enabled", ["youtube", "tiktok"])
        assert await settings_service.get("platforms.enabled") == ["youtube", "tiktok"]

    async def test_bool_setting_round_trip(self, settings_service: SettingsService) -> None:
        await settings_service.set("cache.enabled", False)
        assert await settings_service.get("cache.enabled") is False


class TestResetting:
    async def test_reset_restores_default(self, settings_service: SettingsService) -> None:
        default = get_spec("gate.slots").default
        await settings_service.set("gate.slots", 7)
        await settings_service.reset("gate.slots")
        assert await settings_service.get("gate.slots") == default

    async def test_reset_removes_database_row(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await settings_service.set("gate.slots", 7)
        await settings_service.reset("gate.slots")
        async with session_factory() as session:
            rows = (await session.execute(select(Setting))).scalars().all()
        assert rows == []

    async def test_reset_all(self, settings_service: SettingsService) -> None:
        await settings_service.set("gate.slots", 7)
        await settings_service.set("cache.enabled", False)
        await settings_service.reset_all()
        assert await settings_service.get("gate.slots") == get_spec("gate.slots").default
        assert await settings_service.get("cache.enabled") is True

    async def test_reset_untouched_key_is_safe(self, settings_service: SettingsService) -> None:
        """Hech qachon o'zgartirilmagan kalitni tiklash xato bermasligi kerak."""
        assert await settings_service.reset("gate.slots") == get_spec("gate.slots").default


class TestIntrospection:
    async def test_describe_reports_override_state(self, settings_service: SettingsService) -> None:
        before = await settings_service.describe("gate.slots")
        assert before["is_overridden"] is False
        assert before["value"] == before["default"]

        await settings_service.set("gate.slots", 5)
        after = await settings_service.describe("gate.slots")
        assert after["is_overridden"] is True
        assert after["value"] == 5
        assert after["default"] == get_spec("gate.slots").default

    async def test_all_effective_covers_registry(self, settings_service: SettingsService) -> None:
        effective = await settings_service.all_effective()
        assert set(effective) == set(REGISTRY)


class TestCorruptedData:
    """Bazadagi qiymat buzilgan bo'lsa xizmat to'xtamasligi kerak."""

    async def test_broken_value_falls_back_to_default(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        async with session_factory() as session:
            session.add(Setting(key="gate.slots", value="bu raqam emas"))
            await session.commit()
        await settings_service.refresh()
        assert await settings_service.get("gate.slots") == get_spec("gate.slots").default

    async def test_out_of_range_value_falls_back_to_default(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Reyestr chegarasi keyinroq qattiqlashtirilsa, eski qiymat rad etiladi."""
        async with session_factory() as session:
            session.add(Setting(key="gate.slots", value="99999"))
            await session.commit()
        await settings_service.refresh()
        assert await settings_service.get("gate.slots") == get_spec("gate.slots").default


@pytest.mark.requires_redis
class TestCrossProcessInvalidation:
    """Bir jarayondagi o'zgarish boshqasida ko'rinadimi?"""

    async def test_second_instance_sees_change_after_publish(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis_client: Redis,
    ) -> None:
        writer = SettingsService(session_factory, redis_client)
        reader = SettingsService(session_factory, redis_client)
        await reader.start_listener()
        try:
            assert await reader.get("gate.slots") == get_spec("gate.slots").default
            await writer.set("gate.slots", 6)

            async def reader_sees_new_value() -> bool:
                return bool(await reader.get("gate.slots") == 6)

            assert await wait_for(reader_sees_new_value, limit=5.0), (
                "invalidatsiya signali yetib bormadi yoki kesh tozalanmadi"
            )
        finally:
            await reader.stop_listener()

    async def test_listener_start_is_idempotent(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis_client: Redis,
    ) -> None:
        service = SettingsService(session_factory, redis_client)
        await service.start_listener()
        await service.start_listener()
        try:
            assert service._listener is not None
        finally:
            await service.stop_listener()

    async def test_stop_without_start_is_safe(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        service = SettingsService(session_factory)
        await service.stop_listener()


class TestConcurrency:
    async def test_parallel_reads_are_consistent(self, settings_service: SettingsService) -> None:
        """Ko'p parallel o'qish bir xil natija berishi kerak."""
        await settings_service.set("gate.slots", 4)
        results = await asyncio.gather(*(settings_service.get("gate.slots") for _ in range(50)))
        assert results == [4] * 50

    async def test_parallel_writes_do_not_lose_rows(
        self,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        """Turli kalitlarga bir vaqtda yozish bir-birini o'chirmasligi kerak."""
        keys = ["gate.slots", "limits.free_daily_downloads", "ui.history_page_size"]
        await asyncio.gather(*(settings_service.set(key, 5) for key in keys))
        async with session_factory() as session:
            rows = (await session.execute(select(Setting))).scalars().all()
        assert {row.key for row in rows} == set(keys)
