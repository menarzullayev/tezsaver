"""Navbat va worker.

Testlar haqiqiy arq va haqiqiy Redis bilan ishlaydi: vazifa haqiqatan
navbatga tushadi va worker funksiyasi haqiqiy konteyner bilan bajariladi.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlsplit

import pytest
from aiogram import Bot
from redis.asyncio import Redis

from app.infrastructure.container import QUEUE_NAME, Container
from app.modules.download.infrastructure.queue_service import QueueService
from app.modules.download.infrastructure.url_parser import parse
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.config.settings import BootstrapSettings
from app.worker import download_task
from tests.conftest import TEST_REDIS_URL
from tests.support.factories import create_user
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

USER = 17_000_001
REEL = "https://www.instagram.com/reel/DcyToM_IdCv/"


@pytest.fixture
async def queue_service(
    settings_service: SettingsService,
) -> AsyncIterator[QueueService]:
    """Haqiqiy Redis'ga ulangan navbat xizmati."""
    service = QueueService(TEST_REDIS_URL, settings_service, QUEUE_NAME)
    try:
        yield service
    finally:
        await service.aclose()


class TestQueueToggle:
    async def test_disabled_by_default(self, queue_service: QueueService) -> None:
        """Worker ishga tushirilmagan o'rnatishlarda bot o'zi yuklashi kerak."""
        assert await queue_service.enabled() is False

    async def test_enqueue_returns_none_when_disabled(self, queue_service: QueueService) -> None:
        assert await queue_service.enqueue("download_task", tg_id=USER) is None

    async def test_admin_can_enable_at_runtime(
        self, queue_service: QueueService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("service.use_worker", True)
        assert await queue_service.enabled() is True


class TestEnqueue:
    async def test_job_lands_in_redis(
        self,
        queue_service: QueueService,
        settings_service: SettingsService,
        redis_client: Redis,
    ) -> None:
        await settings_service.set("service.use_worker", True)
        enqueued = await queue_service.enqueue("download_task", tg_id=USER)

        assert enqueued is not None
        assert enqueued.job_id
        # arq vazifalarni navbat nomi bilan saralangan to'plamda saqlaydi.
        assert await redis_client.zcard(QUEUE_NAME) == 1

    async def test_two_jobs_are_both_queued(
        self, queue_service: QueueService, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        await settings_service.set("service.use_worker", True)
        await queue_service.enqueue("download_task", tg_id=USER)
        await queue_service.enqueue("download_task", tg_id=USER + 1)
        assert await redis_client.zcard(QUEUE_NAME) == 2

    async def test_pool_is_reused(
        self, queue_service: QueueService, settings_service: SettingsService
    ) -> None:
        """Har chaqiruvda yangi ulanish ochilsa, ulanishlar tugab qolardi."""
        await settings_service.set("service.use_worker", True)
        await queue_service.enqueue("download_task", tg_id=USER)
        first = queue_service._pool
        await queue_service.enqueue("download_task", tg_id=USER)
        assert queue_service._pool is first


class TestWorkerTask:
    """Worker funksiyasi haqiqiy konteyner bilan bajariladi."""

    @staticmethod
    def _ctx(container: Container, bot: Bot) -> dict[str, Any]:
        return {"container": container, "bot": bot}

    async def test_cached_download_is_delivered(
        self, container: Container, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await container.cache.store(
            platform="instagram",
            media_id="DcyToM_IdCv",
            quality="720p",
            file_id="WORKER-VIDEO",
            title="Sinov",
        )
        user = await create_user(container.session_factory, tg_id=USER)
        parsed = parse(REEL)

        result = await download_task(
            self._ctx(container, bot),
            user_db_id=user.id,
            tg_id=USER,
            chat_id=USER,
            notice_message_id=555,
            platform=parsed.platform,
            media_id=parsed.media_id,
            canonical_url=parsed.canonical_url,
            original_url=parsed.original_url,
            quality="720p",
            is_pro=True,
            language="uz",
        )

        assert result == "cached"
        videos = [m for m in telegram_state.messages_to(USER) if m.method == "sendVideo"]
        assert videos and videos[-1].payload["video"] == "WORKER-VIDEO"

    async def test_notice_is_removed_after_delivery(
        self, container: Container, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        user = await create_user(container.session_factory, tg_id=USER)
        parsed = parse(REEL)

        await download_task(
            self._ctx(container, bot),
            user_db_id=user.id,
            tg_id=USER,
            chat_id=USER,
            notice_message_id=555,
            platform=parsed.platform,
            media_id=parsed.media_id,
            canonical_url=parsed.canonical_url,
            original_url=parsed.original_url,
            quality="720p",
            is_pro=True,
            language="uz",
        )
        assert [m for m in telegram_state.sent if m.method == "deleteMessage"]

    async def test_daily_limit_reports_in_user_language(
        self, container: Container, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Xatolik xabari foydalanuvchi tilida bo'lishi kerak."""
        await container.settings.set("limits.free_daily_downloads", 1)
        await container.limits.consume_daily(USER, is_pro=False)
        await container.cache.store(
            platform="instagram", media_id="DcyToM_IdCv", quality="720p", file_id="X"
        )
        user = await create_user(container.session_factory, tg_id=USER)
        parsed = parse(REEL)

        result = await download_task(
            self._ctx(container, bot),
            user_db_id=user.id,
            tg_id=USER,
            chat_id=USER,
            notice_message_id=555,
            platform=parsed.platform,
            media_id=parsed.media_id,
            canonical_url=parsed.canonical_url,
            original_url=parsed.original_url,
            quality="720p",
            is_pro=False,
            language="ru",
        )

        assert result.startswith("failed:")
        edits = [m for m in telegram_state.sent if m.method == "editMessageText"]
        assert any("лимит" in str(m.payload.get("text", "")).lower() for m in edits)

    async def test_unknown_media_does_not_crash_the_worker(
        self, container: Container, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Yuklash yiqilsa worker jarayoni to'xtamasligi kerak."""
        user = await create_user(container.session_factory, tg_id=USER)
        result = await download_task(
            self._ctx(container, bot),
            user_db_id=user.id,
            tg_id=USER,
            chat_id=USER,
            notice_message_id=555,
            platform="instagram",
            media_id="mavjudEmas",
            canonical_url="https://www.instagram.com/reel/mavjudEmas/",
            original_url="https://www.instagram.com/reel/mavjudEmas/",
            quality="720p",
            is_pro=True,
            language="uz",
        )
        assert result.startswith("failed:")


class TestWorkerSettings:
    def test_queue_name_matches_the_container(self) -> None:
        """Bot va worker bir xil navbatni ishlatishi shart."""
        from app.worker import WorkerSettings

        assert WorkerSettings.queue_name == QUEUE_NAME

    def test_task_is_registered(self) -> None:
        from app.worker import WorkerSettings

        assert download_task in WorkerSettings.functions

    def test_job_timeout_exceeds_download_timeout(self) -> None:
        """Worker vazifani xizmatning o'z chegarasidan oldin uzmasligi kerak."""
        from app.modules.settings.domain.registry import get_spec
        from app.worker import WorkerSettings

        assert WorkerSettings.job_timeout > get_spec("limits.job_timeout_seconds").default


class TestWorkerLifecycle:
    """Worker startup/shutdown va Redis sozlamalari."""

    async def test_startup_builds_container(
        self, bootstrap_settings: BootstrapSettings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """startup xizmatlar konteynerini quradi va ctx ga joylaydi."""
        import app.worker as worker_module

        # get_settings va make_bot ni test bootstrap'iga yo'naltiramiz.
        monkeypatch.setattr(worker_module, "get_settings", lambda: bootstrap_settings)
        # Birinchi getMe (heartbeat pulse) tarmoqqa chiqmasin: bot real, faqat get_me soxta.
        from app.main import make_bot as real_make_bot

        def make_bot_with_fake_get_me(settings: BootstrapSettings) -> Any:
            bot = real_make_bot(settings)

            async def get_me() -> None:
                return None

            monkeypatch.setattr(bot, "get_me", get_me)
            return bot

        monkeypatch.setattr(worker_module, "make_bot", make_bot_with_fake_get_me)

        # Ishlab chiqarishda sxemani alembic yoki bot yaratadi — worker uni
        # mavjud deb hisoblaydi.
        from app.shared.core.db import create_all, make_engine

        schema_engine = make_engine(bootstrap_settings.DB_URL)
        await create_all(schema_engine)
        await schema_engine.dispose()

        ctx: dict[str, object] = {}
        await worker_module.startup(ctx)
        try:
            assert "container" in ctx
            assert "bot" in ctx
            assert "bootstrap" in ctx
        finally:
            await worker_module.shutdown(ctx)

    async def test_shutdown_is_safe_without_startup(self) -> None:
        """shutdown bo'sh ctx bilan ham xatosiz ishlashi kerak."""
        import app.worker as worker_module

        await worker_module.shutdown({})

    async def test_redis_settings_come_from_env(
        self, bootstrap_settings: BootstrapSettings, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import app.worker as worker_module

        monkeypatch.setattr(worker_module, "get_settings", lambda: bootstrap_settings)
        settings = worker_module.WorkerSettings.redis_settings
        # Worker sozlamalar manbaidan (REDIS_URL) host oladi. Hostni qat'iy qiymatga
        # (localhost) emas, sozlamaning o'ziga solishtiramiz: CI va lokal runner'da host
        # har xil bo'lishi mumkin.
        assert settings.host == urlsplit(bootstrap_settings.REDIS_URL).hostname


class TestWorkerEdit:
    """Kutish xabarini yangilash — Telegram xatosida yangi xabar yuboradi."""

    async def test_edit_falls_back_to_send(
        self, container: Container, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """editMessageText yiqilsa, sendMessage bilan xabar yetkaziladi."""
        from app.worker import _edit

        telegram_state.fail("editMessageText", 400, "message to edit not found")
        await _edit(bot, chat_id=555, message_id=999, text="xabar")

        assert [m for m in telegram_state.sent if m.method == "sendMessage"]
