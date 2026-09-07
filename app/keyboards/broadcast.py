"""Broadcast admin paneli — inline klaviaturalar."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.i18n.translator import BoundTranslator
from app.models.broadcast import BroadcastCampaign, BroadcastDraft, CampaignStatus


def main_menu(t: BoundTranslator) -> InlineKeyboardMarkup:
    """Asosiy broadcast menyusi.

    Auditoriya soni xabar matnida ko'rsatiladi, tugmalarda emas.
    """
    b = InlineKeyboardBuilder()
    b.button(text=t("admin.bc_btn_new"), callback_data="bc:new")
    b.button(text=t("admin.bc_btn_campaigns"), callback_data="bc:view:camps")
    b.button(text=t("admin.bc_btn_stats"), callback_data="bc:view:stats")
    b.button(text=t("admin.bc_btn_drafts"), callback_data="bc:view:drafts")
    b.button(text=t("admin.bc_btn_help"), callback_data="bc:view:help")
    b.adjust(2, 2, 1)
    b.row(_back_panel(t))
    return b.as_markup()


def segment_picker(t: BoundTranslator) -> InlineKeyboardMarkup:
    """Auditoriya segmentini tanlash."""
    b = InlineKeyboardBuilder()
    b.button(text=t("admin.bc_seg_all"), callback_data="bc:seg:all")
    b.button(text=t("admin.bc_seg_uz"), callback_data="bc:seg:uz")
    b.button(text=t("admin.bc_seg_ru"), callback_data="bc:seg:ru")
    b.button(text=t("admin.bc_seg_en"), callback_data="bc:seg:en")
    b.button(text=t("admin.bc_seg_active7"), callback_data="bc:seg:7d")
    b.button(text=t("admin.bc_seg_pro"), callback_data="bc:seg:pro")
    b.adjust(2, 2, 2)
    b.row(_back_menu(t))
    return b.as_markup()


def preview_actions(t: BoundTranslator, *, audience: int) -> InlineKeyboardMarkup:
    """Matn kiritilgach — test / yuborish / saqlash."""
    b = InlineKeyboardBuilder()
    b.button(text=t("admin.bc_btn_test"), callback_data="bc:act:test")
    b.button(text=t("admin.bc_btn_send", count=audience), callback_data="bc:act:send")
    b.button(text=t("admin.bc_btn_send_announce", count=audience), callback_data="bc:act:announce")
    b.button(text=t("admin.bc_btn_save_draft"), callback_data="bc:act:save")
    b.button(text=t("admin.bc_btn_cancel"), callback_data="bc:act:cancel")
    b.adjust(2, 1, 2)
    b.row(_back_menu(t))
    return b.as_markup()


def campaigns_list(t: BoundTranslator, campaigns: list[BroadcastCampaign]) -> InlineKeyboardMarkup:
    """Kampaniyalar ro'yxati + boshqaruv tugmalari."""
    b = InlineKeyboardBuilder()
    for c in campaigns[:5]:
        state = c.status
        label = f"#{c.id} {state} {c.sent}/{c.total}"
        b.button(text=label[:64], callback_data=f"bc:cmp:{c.id}:v")
    b.adjust(1)
    b.row(_back_menu(t))
    return b.as_markup()


def campaign_detail(t: BoundTranslator, campaign_id: int, *, state: str) -> InlineKeyboardMarkup:
    """Bitta kampaniya boshqaruvi."""
    b = InlineKeyboardBuilder()
    if state in (CampaignStatus.RUNNING, "running"):
        b.button(text=t("admin.bc_btn_pause"), callback_data=f"bc:cmp:{campaign_id}:p")
        b.button(text=t("admin.bc_btn_stop"), callback_data=f"bc:cmp:{campaign_id}:s")
    elif state == "paused":
        b.button(text=t("admin.bc_btn_resume"), callback_data=f"bc:cmp:{campaign_id}:r")
        b.button(text=t("admin.bc_btn_stop"), callback_data=f"bc:cmp:{campaign_id}:s")
    b.button(text=t("admin.bc_btn_export"), callback_data=f"bc:cmp:{campaign_id}:x")
    b.adjust(2, 1)
    b.row(_back_menu(t))
    return b.as_markup()


def drafts_list(t: BoundTranslator, drafts: list[BroadcastDraft]) -> InlineKeyboardMarkup:
    """Draftlar — tanlash tugmasi."""
    b = InlineKeyboardBuilder()
    for d in drafts[:8]:
        b.button(text=f"📄 {d.name}"[:64], callback_data=f"bc:drft:{d.id}")
    b.adjust(1)
    b.row(_back_menu(t))
    return b.as_markup()


def _cancel_only(t: BoundTranslator) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("admin.bc_btn_cancel"), callback_data="bc:act:cancel")
    return b.as_markup()


def _back_menu(t: BoundTranslator) -> InlineKeyboardButton:
    return _btn(t("admin.bc_btn_back_menu"), "bc:menu")


def _back_panel(t: BoundTranslator) -> InlineKeyboardButton:
    return _btn(t("common.back"), "adm:panel")


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)
