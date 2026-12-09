"""Homiy obuna (gate) klaviaturasi."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.modules.sponsors.infrastructure.gate_service import GateChannel
from app.shared.i18n.translator import BoundTranslator


def gate_keyboard(
    channels: tuple[GateChannel, ...],
    t: BoundTranslator,
    *,
    pending_token: str,
    paid_stars: int = 0,
) -> InlineKeyboardMarkup:
    """Homiy kanallar va tasdiqlash tugmasi.

    `pending_token` kutilayotgan so'rovni saqlaydi — obunadan keyin
    foydalanuvchi havolani qayta yubormasligi kerak (ADR-002 talabi).
    """
    builder = InlineKeyboardBuilder()
    for channel in channels:
        builder.row(
            InlineKeyboardButton(
                text=t("gate.subscribe_button", title=channel.title),
                url=channel.invite_link,
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=t("gate.check_button"), callback_data=f"gate:check:{pending_token}"
        )
    )
    if paid_stars > 0:
        builder.row(
            InlineKeyboardButton(
                text=t("paid.gate_button", stars=paid_stars),
                callback_data=f"pay:{pending_token}:",
            )
        )
    builder.row(InlineKeyboardButton(text=t("gate.pro_button"), callback_data="pro:open"))
    return builder.as_markup()
