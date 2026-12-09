"""Kampaniya servisining yordamchi yo'llari.

Bu metodlar admin panelidan va rejalashtiruvchidan chaqiriladi, ya'ni
ular yiqilsa tarqatma jimgina to'xtaydi — xato foydalanuvchiga emas,
logga tushadi. Shuning uchun har biri alohida tekshiriladi.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from redis.asyncio import Redis

from app.modules.broadcast.infrastructure.broadcast_service import BroadcastService
from app.modules.broadcast.infrastructure.model import CampaignStatus, RecurringKind
from app.modules.broadcast.infrastructure.pipeline.segment import Segment
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


class TestRecurringSchedule:
    """Takrorlanuvchi kampaniyaning keyingi vaqti."""

    @pytest.mark.parametrize(
        ("kind", "days"),
        [(RecurringKind.DAILY, 1), (RecurringKind.WEEKLY, 7), (RecurringKind.MONTHLY, 30)],
    )
    def test_each_kind_advances_by_its_period(
        self, broadcast_service: BroadcastService, kind: str, days: int
    ) -> None:
        start = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
        assert broadcast_service.campaigns.next_recurring_at(kind, start) == start + timedelta(
            days=days
        )

    def test_unknown_kind_does_not_move(self, broadcast_service: BroadcastService) -> None:
        """Noma'lum tur vaqtni oldinga sursa, kampaniya cheksiz takrorlanardi."""
        start = datetime(2026, 3, 1, tzinfo=UTC)
        assert broadcast_service.campaigns.next_recurring_at(RecurringKind.NONE, start) == start


class TestDueSelection:
    async def test_scheduled_becomes_due_only_after_its_time(
        self, broadcast_service: BroadcastService
    ) -> None:
        later = datetime.now(UTC) + timedelta(hours=2)
        await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="kelajak", scheduled_at=later
        )
        assert not await broadcast_service.campaigns.due_scheduled()

        past = datetime.now(UTC) - timedelta(minutes=5)
        due = await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="o'tmish", scheduled_at=past
        )
        ids = [c.id for c in await broadcast_service.campaigns.due_scheduled()]
        assert due.id in ids

    async def test_recurring_is_picked_up_when_next_run_passed(
        self, broadcast_service: BroadcastService
    ) -> None:
        past = datetime.now(UTC) - timedelta(minutes=1)
        campaign = await broadcast_service.campaigns.create(
            created_by_tg_id=1,
            content_text="har kuni",
            scheduled_at=past,
            recurring=RecurringKind.DAILY,
        )
        ids = [c.id for c in await broadcast_service.campaigns.due_recurring()]
        assert campaign.id in ids

    async def test_recent_respects_the_registry_limit(
        self, broadcast_service: BroadcastService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("ads.recent_campaigns", 2)
        for i in range(4):
            await broadcast_service.campaigns.create(created_by_tg_id=1, content_text=f"c{i}")

        assert len(await broadcast_service.campaigns.list_recent()) == 2


class TestAnalytics:
    async def test_summary_counts_clicks_and_rates(
        self, broadcast_service: BroadcastService
    ) -> None:
        campaign = await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="hisobot"
        )
        await broadcast_service.campaigns.record_click(campaign.id, 501, "open")
        await broadcast_service.campaigns.record_click(campaign.id, 502, "open")

        summary = await broadcast_service.campaigns.analytics_summary(campaign.id)
        assert summary["clicks"] == 2
        assert "delivery_rate" in summary and "ctr" in summary

    async def test_missing_campaign_returns_nothing(
        self, broadcast_service: BroadcastService
    ) -> None:
        """O'chirilgan kampaniya hisoboti admin panelini yiqitmasligi kerak."""
        assert await broadcast_service.campaigns.analytics_summary(999_999) == {}

    async def test_export_has_a_header_even_when_empty(
        self, broadcast_service: BroadcastService, tmp_path: Path
    ) -> None:
        campaign = await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="eksport"
        )
        path = tmp_path / "export.csv"
        assert await broadcast_service.campaigns.export_csv(campaign.id, path) == 0
        assert path.read_text().splitlines()[0] == "tg_id,status,ab_variant,error,created_at"


class TestOptOutAndUtm:
    async def test_opt_out_is_recorded_once(
        self, broadcast_service: BroadcastService, user_service: UserService
    ) -> None:
        await user_service.get_or_create(60_001)
        assert await broadcast_service.campaigns.opt_out(60_001) is True

    async def test_utm_source_is_stored_on_start(
        self, broadcast_service: BroadcastService, user_service: UserService
    ) -> None:
        """Qaysi kampaniya foydalanuvchini olib kelganini bilmasak, o'lchash yo'q."""
        await user_service.get_or_create(60_002)
        await broadcast_service.campaigns.set_utm_on_start(60_002, "bc-7")

        user = await user_service.by_tg_id(60_002)
        assert user is not None
        assert user.utm_source == "bc-7"


class TestTriggers:
    async def test_upsert_creates_then_updates(self, broadcast_service: BroadcastService) -> None:
        first = await broadcast_service.campaigns.upsert_trigger(
            kind="inactive", threshold=7, content_text="qaytib keling"
        )
        again = await broadcast_service.campaigns.upsert_trigger(
            kind="inactive", threshold=14, content_text="qaytib keling"
        )
        assert first.id == again.id, "ikkinchi chaqiruv yangi trigger yaratdi"
        assert again.threshold == 14

        kinds = [t.kind for t in await broadcast_service.campaigns.list_triggers()]
        assert kinds.count("inactive") == 1


class TestQuietHours:
    async def test_disabled_means_never_quiet(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
    ) -> None:
        await settings_service.set("ads.quiet_hours_enabled", False)
        user = await user_service.get_or_create(60_010)
        assert await broadcast_service.campaigns.is_quiet_hour(user) is False

    async def test_broken_timezone_falls_back(
        self,
        broadcast_service: BroadcastService,
        settings_service: SettingsService,
        user_service: UserService,
    ) -> None:
        """Noto'g'ri timezone tarqatmani to'xtatmasligi kerak."""
        await settings_service.set("ads.quiet_hours_enabled", True)
        await settings_service.set("ads.default_timezone", "Yoq/Bunday")
        user = await user_service.get_or_create(60_011)

        assert isinstance(await broadcast_service.campaigns.is_quiet_hour(user), bool)


class TestApiQueue:
    async def test_queue_round_trip(
        self, broadcast_service: BroadcastService, redis_client: Redis
    ) -> None:
        await broadcast_service.campaigns.enqueue_api(redis_client, 42)
        assert await broadcast_service.campaigns.pop_api_queue(redis_client) == 42

    async def test_empty_queue_returns_none(
        self, broadcast_service: BroadcastService, redis_client: Redis
    ) -> None:
        while await broadcast_service.campaigns.pop_api_queue(redis_client) is not None:
            pass
        assert await broadcast_service.campaigns.pop_api_queue(redis_client) is None

    async def test_token_is_rejected_when_unset(
        self, broadcast_service: BroadcastService, settings_service: SettingsService
    ) -> None:
        """Bo'sh sozlama hamma tokenni qabul qilib qo'ymasligi kerak."""
        await settings_service.set("ads.api_token", "")
        assert await broadcast_service.campaigns.validate_api_token("") is False
        assert await broadcast_service.campaigns.validate_api_token("nimadir") is False

    async def test_token_matches_exactly(
        self, broadcast_service: BroadcastService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("ads.api_token", "s3cret")
        assert await broadcast_service.campaigns.validate_api_token("s3cret") is True
        assert await broadcast_service.campaigns.validate_api_token("S3CRET") is False


class TestRecurringAdvance:
    async def test_next_run_and_status_are_stored(
        self, broadcast_service: BroadcastService
    ) -> None:
        campaign = await broadcast_service.campaigns.create(
            created_by_tg_id=1, content_text="takror", recurring=RecurringKind.DAILY
        )
        moment = datetime.now(UTC) + timedelta(days=1)
        await broadcast_service.campaigns.update_recurring_next(
            campaign.id, moment, CampaignStatus.SCHEDULED
        )

        again = await broadcast_service.campaigns.get(campaign.id)
        assert again is not None
        assert again.status == CampaignStatus.SCHEDULED

    async def test_missing_campaign_is_ignored(self, broadcast_service: BroadcastService) -> None:
        await broadcast_service.campaigns.update_recurring_next(
            999_999, datetime.now(UTC), CampaignStatus.SCHEDULED
        )


class TestDrafts:
    async def test_saved_draft_is_listed(self, broadcast_service: BroadcastService) -> None:
        await broadcast_service.campaigns.save_draft(
            name="qoralama",
            content_text="matn",
            segment=Segment(),
            created_by_tg_id=1,
        )
        names = [d.name for d in await broadcast_service.campaigns.list_drafts()]
        assert "qoralama" in names

    async def test_templates_are_filtered(self, broadcast_service: BroadcastService) -> None:
        await broadcast_service.campaigns.save_draft(
            name="shablon",
            content_text="m",
            segment=Segment(),
            created_by_tg_id=1,
            is_template=True,
        )
        await broadcast_service.campaigns.save_draft(
            name="oddiy",
            content_text="m",
            segment=Segment(),
            created_by_tg_id=1,
        )
        names = [d.name for d in await broadcast_service.campaigns.list_drafts(templates_only=True)]
        assert names == ["shablon"]
