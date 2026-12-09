"""Homiylar, kanallar va slot ijaralari (ADR-002)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateService
from app.modules.sponsors.infrastructure.model import PlacementStatus
from app.modules.sponsors.infrastructure.sponsor_service import (
    SlotOutOfRangeError,
    SlotTakenError,
    SponsorService,
)
from app.shared.core.errors import TezSaverError
from tests.support.factories import create_user

pytestmark = pytest.mark.integration

CHANNEL_CHAT = -1005000000001


async def _channel(service: SponsorService, *, chat_id: int = CHANNEL_CHAT) -> int:
    """Homiy va kanal yaratib, kanal identifikatorini qaytaradi."""
    sponsor = await service.add_sponsor(name="Test homiy", contact="@sponsor")
    channel = await service.add_channel(
        sponsor_id=sponsor.id,
        chat_id=chat_id,
        title=f"Kanal {chat_id}",
        invite_link="https://t.me/joinchat/abc",
    )
    return channel.id


class TestSponsorsAndChannels:
    async def test_sponsor_is_created(self, sponsor_service: SponsorService) -> None:
        sponsor = await sponsor_service.add_sponsor(name="  Homiy A  ")
        assert sponsor.name == "Homiy A"
        assert sponsor.id > 0

    async def test_channel_is_attached(self, sponsor_service: SponsorService) -> None:
        sponsor = await sponsor_service.add_sponsor(name="Homiy A")
        channel = await sponsor_service.add_channel(
            sponsor_id=sponsor.id,
            chat_id=CHANNEL_CHAT,
            title="Kanal",
            invite_link="https://t.me/x",
        )
        assert channel.sponsor_id == sponsor.id
        assert channel.is_active is True

    async def test_listing_includes_channels(self, sponsor_service: SponsorService) -> None:
        await _channel(sponsor_service)
        sponsors = await sponsor_service.list_sponsors()
        assert len(sponsors) == 1
        assert len(sponsors[0].channels) == 1


class TestSlotRental:
    async def test_slot_becomes_active_immediately(self, sponsor_service: SponsorService) -> None:
        channel_id = await _channel(sponsor_service)
        placement = await sponsor_service.rent_slot(
            channel_id=channel_id, slot_no=1, days=30, fee=500_000
        )
        assert placement.status == PlacementStatus.ACTIVE
        assert (placement.ends_at - placement.starts_at).days == 30

    async def test_future_slot_is_scheduled(self, sponsor_service: SponsorService) -> None:
        channel_id = await _channel(sponsor_service)
        placement = await sponsor_service.rent_slot(
            channel_id=channel_id,
            slot_no=1,
            days=30,
            fee=500_000,
            starts_at=datetime.now(UTC) + timedelta(days=5),
        )
        assert placement.status == PlacementStatus.SCHEDULED

    async def test_slot_number_is_bounded_by_settings(
        self, sponsor_service: SponsorService, settings_service: SettingsService
    ) -> None:
        """ADR-012: slotlar soni admin tomonidan boshqariladi."""
        await settings_service.set("gate.slots", 2)
        channel_id = await _channel(sponsor_service)
        with pytest.raises(SlotOutOfRangeError):
            await sponsor_service.rent_slot(channel_id=channel_id, slot_no=3, days=30, fee=1)

    async def test_raising_the_limit_frees_a_slot(
        self, sponsor_service: SponsorService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("gate.slots", 2)
        channel_id = await _channel(sponsor_service)
        with pytest.raises(SlotOutOfRangeError):
            await sponsor_service.rent_slot(channel_id=channel_id, slot_no=3, days=1, fee=1)

        await settings_service.set("gate.slots", 5)
        placement = await sponsor_service.rent_slot(channel_id=channel_id, slot_no=3, days=1, fee=1)
        assert placement.slot_no == 3

    async def test_overlapping_rental_is_refused(self, sponsor_service: SponsorService) -> None:
        """Ikki homiyga bir slotni sotib yubormaslik kerak."""
        first = await _channel(sponsor_service)
        second = await _channel(sponsor_service, chat_id=CHANNEL_CHAT - 1)

        await sponsor_service.rent_slot(channel_id=first, slot_no=1, days=30, fee=1)
        with pytest.raises(SlotTakenError):
            await sponsor_service.rent_slot(channel_id=second, slot_no=1, days=30, fee=1)

    async def test_non_overlapping_rental_is_allowed(self, sponsor_service: SponsorService) -> None:
        first = await _channel(sponsor_service)
        second = await _channel(sponsor_service, chat_id=CHANNEL_CHAT - 1)

        await sponsor_service.rent_slot(channel_id=first, slot_no=1, days=10, fee=1)
        placement = await sponsor_service.rent_slot(
            channel_id=second,
            slot_no=1,
            days=10,
            fee=1,
            starts_at=datetime.now(UTC) + timedelta(days=11),
        )
        assert placement.status == PlacementStatus.SCHEDULED

    async def test_cancelled_slot_frees_the_period(self, sponsor_service: SponsorService) -> None:
        first = await _channel(sponsor_service)
        second = await _channel(sponsor_service, chat_id=CHANNEL_CHAT - 1)

        placement = await sponsor_service.rent_slot(channel_id=first, slot_no=1, days=30, fee=1)
        await sponsor_service.cancel(placement.id)
        await sponsor_service.rent_slot(channel_id=second, slot_no=1, days=30, fee=1)

    async def test_cancelling_unknown_slot_raises(self, sponsor_service: SponsorService) -> None:
        with pytest.raises(TezSaverError):
            await sponsor_service.cancel(999_999)


class TestStatusRefresh:
    async def test_scheduled_becomes_active(self, sponsor_service: SponsorService) -> None:
        channel_id = await _channel(sponsor_service)
        await sponsor_service.rent_slot(
            channel_id=channel_id,
            slot_no=1,
            days=30,
            fee=1,
            starts_at=datetime.now(UTC) + timedelta(hours=1),
        )
        activated, _ = await sponsor_service.refresh_statuses(
            now=datetime.now(UTC) + timedelta(hours=2)
        )
        assert activated == 1

    async def test_active_becomes_finished(self, sponsor_service: SponsorService) -> None:
        channel_id = await _channel(sponsor_service)
        await sponsor_service.rent_slot(channel_id=channel_id, slot_no=1, days=1, fee=1)
        _, finished = await sponsor_service.refresh_statuses(
            now=datetime.now(UTC) + timedelta(days=2)
        )
        assert finished == 1

    async def test_finished_slot_leaves_the_gate(
        self, sponsor_service: SponsorService, gate_service: GateService
    ) -> None:
        """Muddati tugagan slot gate'da ko'rsatilmasligi kerak."""
        channel_id = await _channel(sponsor_service)
        await sponsor_service.rent_slot(channel_id=channel_id, slot_no=1, days=1, fee=1)
        assert len(await gate_service.active_channels()) == 1

        await sponsor_service.refresh_statuses(now=datetime.now(UTC) + timedelta(days=2))
        assert await gate_service.active_channels() == []


class TestReporting:
    async def test_report_counts_subscribers(
        self, sponsor_service: SponsorService, gate_service: GateService
    ) -> None:
        """Bu raqam — homiyni uzaytirishga ko'ndiradigan yagona argument."""
        channel_id = await _channel(sponsor_service)
        placement = await sponsor_service.rent_slot(
            channel_id=channel_id, slot_no=1, days=30, fee=1
        )

        channels = await gate_service.active_channels()
        for tg_id in (101, 102, 103):
            user = await create_user(sponsor_service._session_factory, tg_id=tg_id)
            await gate_service.record_subscriptions(user.id, channels)

        report = await sponsor_service.report(placement.id)
        assert report is not None
        assert report.subscribers == 3
        assert report.is_active is True
        assert report.days_left >= 28

    async def test_report_for_unknown_placement(self, sponsor_service: SponsorService) -> None:
        assert await sponsor_service.report(999_999) is None

    async def test_listing_reports_each_slot(
        self, sponsor_service: SponsorService, settings_service: SettingsService
    ) -> None:
        await settings_service.set("gate.slots", 3)
        for index in range(1, 4):
            channel_id = await _channel(sponsor_service, chat_id=CHANNEL_CHAT - index)
            await sponsor_service.rent_slot(
                channel_id=channel_id, slot_no=index, days=30, fee=index * 1000
            )

        reports = await sponsor_service.list_placements()
        assert [r.slot_no for r in reports] == [1, 2, 3]
        assert all(r.subscribers == 0 for r in reports)

    async def test_only_active_filter(self, sponsor_service: SponsorService) -> None:
        channel_id = await _channel(sponsor_service)
        placement = await sponsor_service.rent_slot(
            channel_id=channel_id, slot_no=1, days=30, fee=1
        )
        await sponsor_service.cancel(placement.id)
        assert await sponsor_service.list_placements(only_active=True) == []
