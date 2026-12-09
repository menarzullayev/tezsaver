"""`python -m app.sweep` — kampaniya taymerining kirish nuqtasi.

Bu skript `tezsaver-sweep.timer` orqali har 5 daqiqada ishlaydi va u
yiqilsa rejalashtirilgan kampaniyalar JIMGINA ketmay qoladi: admin
"⏰ rejalashtirildi" javobini olgan, ammo hech kim xabar olmaydi.
Aynan shu holat 2026-09-10 da topilgan edi va skript shuning uchun
yozilgan — endi skriptning o'zi ham sinaladi.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import sweep
from app.modules.broadcast.infrastructure.model import CampaignStatus
from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService
from app.shared.config.settings import BootstrapSettings, ConfigurationError
from app.shared.core.db import create_all, make_engine, make_session_factory
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


@pytest.fixture
async def sweep_db(
    bootstrap_settings: BootstrapSettings, bot: Bot, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Skriptni test bazasi va test Telegram serveriga qaratadi.

    Skript konteynerni O'ZI quradi va oxirida yopadi — shuning uchun unga
    tayyor `engine` berilmaydi, faqat `DB_URL` boshqa joyga ko'rsatiladi.
    """
    engine = make_engine(bootstrap_settings.DB_URL)
    await create_all(engine)
    monkeypatch.setattr(sweep, "get_settings", lambda: bootstrap_settings)
    monkeypatch.setattr(sweep, "make_bot", lambda _bootstrap: bot)
    try:
        yield make_session_factory(engine)
    finally:
        await engine.dispose()


class TestSweepRun:
    async def test_empty_queue_sends_nothing(
        self, sweep_db: async_sessionmaker[AsyncSession], telegram_state: TelegramState
    ) -> None:
        """Ish yo'q bo'lsa skript jimgina tugaydi — har 5 daqiqada shunday."""
        await sweep.run()

        assert not [m for m in telegram_state.sent if m.method == "sendMessage"]

    async def test_a_due_campaign_is_actually_delivered(
        self, sweep_db: async_sessionmaker[AsyncSession], telegram_state: TelegramState
    ) -> None:
        settings = SettingsService(sweep_db)
        await UserService(sweep_db, settings).get_or_create(700_501)
        campaign = await BroadcastCampaignService(sweep_db, settings).create(
            created_by_tg_id=900_001,
            content_text="Rejalashtirilgan e'lon",
            scheduled_at=datetime.now(UTC) - timedelta(minutes=1),
        )

        await sweep.run()

        texts = [str(m.payload.get("text", "")) for m in telegram_state.sent]
        assert any("Rejalashtirilgan e'lon" in text for text in texts), texts
        after = await BroadcastCampaignService(sweep_db, settings).get(campaign.id)
        assert after is not None
        assert after.status != CampaignStatus.SCHEDULED, "kampaniya navbatda qoldi"

    async def test_a_future_campaign_is_left_alone(
        self, sweep_db: async_sessionmaker[AsyncSession], telegram_state: TelegramState
    ) -> None:
        settings = SettingsService(sweep_db)
        await UserService(sweep_db, settings).get_or_create(700_502)
        await BroadcastCampaignService(sweep_db, settings).create(
            created_by_tg_id=900_001,
            content_text="Ertaga",
            scheduled_at=datetime.now(UTC) + timedelta(hours=1),
        )

        await sweep.run()

        assert not any("Ertaga" in str(m.payload.get("text", "")) for m in telegram_state.sent)


class TestSweepCli:
    def test_broken_configuration_exits_with_1(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """systemd `Type=oneshot` uchun kod muhim: 0 bo'lsa nosozlik ko'rinmaydi."""

        def explode() -> BootstrapSettings:
            raise ConfigurationError("BOT_TOKEN yo'q")

        monkeypatch.setattr(sweep, "get_settings", explode)
        assert sweep.main() == 1

    def test_a_clean_run_exits_with_0(
        self, bootstrap_settings: BootstrapSettings, bot: Bot, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def nothing() -> None:
            return None

        monkeypatch.setattr(sweep, "run", nothing)
        assert sweep.main() == 0
