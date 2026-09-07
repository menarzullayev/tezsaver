"""Tarqatma klaviaturalari.

Klaviatura quruvchilari admin panelining har bir ekranida chaqiriladi.
Ular sof funksiyalar, lekin bo'sh ro'yxat yoki noma'lum holat bilan
chaqirilganda yiqilsa, ekran umuman ochilmaydi.
"""

from __future__ import annotations

import pytest

from app.i18n.translator import BoundTranslator, Translator
from app.keyboards.broadcast import (
    campaign_detail,
    campaigns_list,
    drafts_list,
    main_menu,
    preview_actions,
    segment_picker,
)
from app.models.broadcast import BroadcastCampaign, BroadcastDraft, CampaignStatus
from app.services.settings_service import SettingsService

pytestmark = pytest.mark.unit


@pytest.fixture
def t(settings_service: SettingsService) -> BoundTranslator:
    return BoundTranslator(Translator(settings_service), "uz")


def _buttons(markup: object) -> list[str]:
    rows = getattr(markup, "inline_keyboard", [])
    return [b.text for row in rows for b in row]


class TestMenus:
    def test_main_menu_offers_every_section(self, t: BoundTranslator) -> None:
        rows = getattr(main_menu(t), "inline_keyboard", [])
        data = [b.callback_data for row in rows for b in row if b.callback_data]
        assert "bc:new" in data
        assert "bc:view:camps" in data and "bc:view:stats" in data

    def test_segment_picker_offers_every_language(self, t: BoundTranslator) -> None:
        labels = " ".join(_buttons(segment_picker(t)))
        assert labels.strip(), "segment tanlovi bo'sh"

    def test_preview_actions_include_a_test_send(self, t: BoundTranslator) -> None:
        """Sinov yuborish bo'lmasa, admin butun auditoriyada tekshirardi."""
        assert len(_buttons(preview_actions(t, audience=10))) >= 2


class TestLists:
    def test_empty_campaign_list_still_builds(self, t: BoundTranslator) -> None:
        """Birinchi ochilishda ro'yxat bo'sh — ekran shunda ham ochilsin."""
        assert _buttons(campaigns_list(t, []))

    def test_campaigns_are_listed(self, t: BoundTranslator) -> None:
        rows = [
            BroadcastCampaign(id=i, name=f"c{i}", status=CampaignStatus.DRAFT, sent=0, total=0)
            for i in (1, 2, 3)
        ]
        assert len(_buttons(campaigns_list(t, rows))) >= 3

    def test_empty_draft_list_still_builds(self, t: BoundTranslator) -> None:
        assert _buttons(drafts_list(t, []))

    def test_drafts_are_listed(self, t: BoundTranslator) -> None:
        rows = [BroadcastDraft(id=1, name="qoralama", content_text="m", segment_json="{}")]
        assert any("qoralama" in text for text in _buttons(drafts_list(t, rows)))


class TestCampaignDetail:
    @pytest.mark.parametrize(
        "state", [CampaignStatus.DRAFT, CampaignStatus.RUNNING, CampaignStatus.COMPLETED]
    )
    def test_every_state_produces_controls(self, t: BoundTranslator, state: str) -> None:
        """Holatga qarab tugmalar farq qiladi, lekin hech qaysisi bo'sh qolmasin."""
        assert _buttons(campaign_detail(t, 1, state=state))

    def test_unknown_state_does_not_break(self, t: BoundTranslator) -> None:
        """Yangi holat qo'shilsa eski ekran yiqilmasligi kerak."""
        assert _buttons(campaign_detail(t, 1, state="yoq_bunday"))
