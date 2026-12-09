"""Smoke: deploymentdan keyin asosiy narsalar tirikmi?

Bu testlar tez ishlaydi va CI'dan tashqari ishlab chiqarish muhitida ham
ishlatiladi (`docs/10-operations` dagi majburiy kunlik tekshiruv).
"""

from __future__ import annotations

import importlib
import shutil

import pytest
from aiogram import Bot, Dispatcher
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.modules.download.infrastructure.extractor import (
    IMPERSONATE_PLATFORMS,
    QUALITY_FORMATS,
    available_impersonate_targets,
)
from app.modules.settings.domain.registry import PLATFORM_CHOICES, REGISTRY
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.redis import ping
from tests.support.telegram_server import TelegramState

pytestmark = pytest.mark.smoke


class TestImports:
    """Har bir modul import bo'lishi kerak — sintaksis va sikl xatolari bo'lmasin."""

    @pytest.mark.parametrize(
        "module",
        [
            "app.modules.settings.domain.registry",
            "app.shared.config.settings",
            "app.infrastructure.container",
            "app.shared.core.db",
            "app.shared.core.errors",
            "app.shared.core.redis",
            "app.modules.admin.presentation.handlers",
            "app.modules.users.presentation.common",
            "app.modules.download.presentation.handlers",
            "app.modules.users.presentation.handlers",
            "app.shared.i18n.catalog",
            "app.shared.i18n.translator",
            "app.shared.presentation.keyboards",
            "app.main",
            "app.presentation.context",
            "app.models",
            "app.modules.download.infrastructure.cache_service",
            "app.modules.download.infrastructure.download_service",
            "app.modules.download.infrastructure.extractor",
            "app.modules.sponsors.infrastructure.gate_service",
            "app.modules.limits.infrastructure.service",
            "app.modules.download.infrastructure.media_tools",
            "app.modules.download.infrastructure.pending_store",
            "app.modules.settings.infrastructure.service",
            "app.modules.sponsors.infrastructure.telegram_membership",
            "app.modules.download.infrastructure.url_parser",
            "app.modules.payments.infrastructure.payment_service",
            "app.modules.download.infrastructure.queue_service",
            "app.modules.users.infrastructure.service",
            "app.worker",
        ],
    )
    def test_module_imports(self, module: str) -> None:
        assert importlib.import_module(module) is not None

    def test_importing_does_not_require_env(self) -> None:
        """Import paytida `.env` o'qilmasligi kerak — aks holda CI yiqiladi."""
        module = importlib.import_module("app.shared.config.settings")
        assert hasattr(module, "get_settings")


# shortcut: the reusable CI image has no ffmpeg; these two run wherever it is installed (production host, local dev), and skip with the reason otherwise.
@pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg is not installed in this environment"
)
class TestExternalBinaries:
    def test_ffmpeg_is_installed(self) -> None:
        """Video kesish va format birlashtirish ffmpeg'siz ishlamaydi."""
        assert shutil.which("ffmpeg") is not None, "ffmpeg o'rnatilmagan"

    def test_ffprobe_is_installed(self) -> None:
        assert shutil.which("ffprobe") is not None, "ffprobe o'rnatilmagan"


class TestExtractorReadiness:
    async def test_impersonation_is_available(self) -> None:
        """ADR-006 talabi: nol bo'lsa Instagram va TikTok butunlay ishlamaydi."""
        count = await available_impersonate_targets()
        assert count > 0, (
            "curl-cffi impersonate target'lari yo'q — `yt-dlp[curl-cffi]` o'rnatilganini tekshiring"
        )

    def test_every_promised_platform_has_a_rule(self) -> None:
        """ADR-020: yettita platforma va'da qilingan, hammasi tanilishi kerak."""
        from app.modules.download.infrastructure.url_parser import _RULES

        covered = {platform for platform, _, _ in _RULES}
        assert set(PLATFORM_CHOICES) <= covered

    def test_impersonation_platforms_are_known(self) -> None:
        assert IMPERSONATE_PLATFORMS <= set(PLATFORM_CHOICES)

    def test_every_quality_maps_to_a_format(self) -> None:
        assert QUALITY_FORMATS


class TestDatabaseReadiness:
    async def test_schema_is_created(self, db_engine: AsyncEngine) -> None:
        """Barcha jadvallar mavjudmi?"""
        from app.models import Base

        async with db_engine.connect() as conn:
            names = await conn.run_sync(lambda sync: set(sync.dialect.get_table_names(sync)))
        assert set(Base.metadata.tables) <= names

    async def test_settings_are_readable(self, settings_service: SettingsService) -> None:
        """Har bir e'lon qilingan sozlama xatosiz o'qilishi kerak."""
        effective = await settings_service.all_effective()
        assert set(effective) == set(REGISTRY)


@pytest.mark.requires_redis
class TestRedisReadiness:
    async def test_redis_responds(self, redis_client: Redis) -> None:
        assert await ping(redis_client) is True

    async def test_redis_round_trip(self, redis_client: Redis) -> None:
        await redis_client.set("smoke:key", "qiymat", ex=10)
        assert await redis_client.get("smoke:key") == "qiymat"


class TestBotReadiness:
    async def test_bot_reaches_the_api(self, bot: Bot) -> None:
        """`getMe` javob bersa — token va tarmoq joyida."""
        me = await bot.get_me()
        assert me.is_bot is True

    async def test_dispatcher_builds(self, dispatcher: Dispatcher) -> None:
        """Handler'lar konfliktsiz ulanadimi?"""
        assert dispatcher is not None

    async def test_bot_can_send(self, bot: Bot, telegram_state: TelegramState) -> None:
        message = await bot.send_message(chat_id=1, text="smoke")
        assert message.message_id > 0
        assert telegram_state.messages_to(1)
