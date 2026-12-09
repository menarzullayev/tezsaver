"""Telegram tomonidagi buyruqlar menyusi.

Kodda 12 ta buyruq bor edi va `getMyCommands` bo'sh qaytardi — ya'ni
foydalanuvchi "/" bosganda hech narsa ko'rmasdi va ularning mavjudligini
bilishning yo'li yo'q edi.
"""

from __future__ import annotations

import json
from typing import ClassVar, cast

import pytest
from aiogram import Bot

from app.modules.admin.infrastructure.bot_profile_service import (
    ADMIN_COMMANDS,
    BOT_DISPLAY_NAME,
    USER_COMMANDS,
    BotProfileService,
)
from app.modules.settings.infrastructure.service import SettingsService
from app.shared.i18n.catalog import CATALOG
from app.shared.i18n.translator import Translator
from tests.support.telegram_server import TelegramState

pytestmark = pytest.mark.integration

ADMIN = 900_777


def _menus(state: TelegramState) -> list[dict[str, object]]:
    return [m.payload for m in state.sent if m.method == "setMyCommands"]


def _names(payload: dict[str, object]) -> list[str]:
    raw = payload["commands"]
    commands = json.loads(raw) if isinstance(raw, str) else cast("list[dict[str, object]]", raw)
    return [str(c["command"]) for c in commands]


def _is_admin_scope(payload: dict[str, object]) -> bool:
    """Menyu aynan admin chatiga o'rnatilganmi."""
    return str(ADMIN) in str(payload.get("scope", ""))


class TestCommandMenu:
    @pytest.fixture
    async def synced(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> TelegramState:
        await BotProfileService(Translator(settings_service)).sync_commands(bot, admin_ids=[ADMIN])
        return telegram_state

    async def test_menu_is_not_empty(self, synced: TelegramState) -> None:
        assert _menus(synced), "menyu umuman o'rnatilmadi"

    async def test_every_language_gets_its_own_menu(
        self, synced: TelegramState, settings_service: SettingsService
    ) -> None:
        languages = {str(m.get("language_code")) for m in _menus(synced) if m.get("language_code")}
        assert languages == set(await Translator(settings_service).available())

    async def test_user_menu_holds_exactly_the_public_commands(self, synced: TelegramState) -> None:
        public = [m for m in _menus(synced) if not _is_admin_scope(m)]
        assert public
        assert _names(public[0]) == list(USER_COMMANDS)

    async def test_admin_sees_the_admin_commands_too(self, synced: TelegramState) -> None:
        """Admin buyruqlari faqat admin chatida ko'rinishi kerak."""
        scoped = [m for m in _menus(synced) if _is_admin_scope(m)]
        assert scoped, "admin uchun alohida menyu o'rnatilmadi"
        names = _names(scoped[0])
        assert set(ADMIN_COMMANDS) <= set(names)
        assert set(USER_COMMANDS) <= set(names)

    async def test_public_menu_hides_admin_commands(self, synced: TelegramState) -> None:
        public = [m for m in _menus(synced) if not _is_admin_scope(m)]
        for menu in public:
            assert not set(ADMIN_COMMANDS) & set(_names(menu)), "admin buyruqlari oshkor bo'ldi"

    async def test_a_telegram_failure_does_not_stop_the_bot(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> None:
        """Menyusiz bot ham ishlaydi — bu yiqilish sababi emas."""
        telegram_state.fail("setMyCommands", code=400, description="Bad Request")
        await BotProfileService(Translator(settings_service)).sync_commands(bot, admin_ids=[ADMIN])


class TestDescriptions:
    """Start bosilishidan oldingi matn.

    `description` — botni birinchi marta ochgan odam ko'radigan yagona matn.
    U bo'sh bo'lsa ekran quruq qoladi va odam nima olishini bilmaydi.
    Telegram chegaralari qat'iy: 512 va 120 belgi.
    """

    LIMITS: ClassVar[dict[str, int]] = {
        "profile.description": 512,
        "profile.short_description": 120,
    }

    @pytest.mark.parametrize("language", list(CATALOG))
    @pytest.mark.parametrize("key", ["profile.description", "profile.short_description"])
    def test_fits_the_telegram_limit(self, key: str, language: str) -> None:
        text = CATALOG[language][key]
        assert text.strip(), f"{language}/{key} bo'sh"
        assert len(text) <= self.LIMITS[key], f"{language}/{key}: {len(text)} > {self.LIMITS[key]}"

    def test_display_name_fits_telegram_limit(self) -> None:
        assert BOT_DISPLAY_NAME.strip()
        assert len(BOT_DISPLAY_NAME) <= 64

    async def test_display_name_is_sent_on_sync(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> None:
        await BotProfileService(Translator(settings_service)).sync_profile(bot)
        names = [m for m in telegram_state.sent if m.method == "setMyName"]
        assert names, "setMyName chaqirilmadi"
        assert names[0].payload.get("name") == BOT_DISPLAY_NAME

    async def test_name_is_not_resent_when_it_already_matches(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> None:
        """Telegram nom o'zgartirishni qattiq cheklaydi (kuzatildi: 21 soat).

        Har restartda qayta yuborish hech narsani o'zgartirmaydi, faqat
        limitga uriladi va logni ogohlantirish bilan to'ldiradi.
        """
        telegram_state.bot_name = BOT_DISPLAY_NAME
        telegram_state.sent.clear()

        await BotProfileService(Translator(settings_service)).sync_profile(bot)

        assert not [m for m in telegram_state.sent if m.method == "setMyName"]

    async def test_both_descriptions_are_sent_for_every_language(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> None:
        await BotProfileService(Translator(settings_service)).sync_profile(bot)

        long_ = [m for m in telegram_state.sent if m.method == "setMyDescription"]
        short = [m for m in telegram_state.sent if m.method == "setMyShortDescription"]
        languages = await Translator(settings_service).available()

        # Har til + tilsiz zaxira ro'yxat.
        assert len(long_) == len(languages) + 1
        assert len(short) == len(languages) + 1
        assert all(str(m.payload.get("description") or "").strip() for m in long_)

    async def test_a_telegram_failure_does_not_stop_the_bot(
        self, bot: Bot, settings_service: SettingsService, telegram_state: TelegramState
    ) -> None:
        telegram_state.fail("setMyDescription", code=400, description="Bad Request")
        await BotProfileService(Translator(settings_service)).sync_profile(bot)


class TestAdminRights:
    """Kanalga qo'shilganda so'raladigan huquqlar.

    Homiy botni admin qilayotganda aynan shu ro'yxatni ko'radi. Sukut
    bo'yicha Telegram story joylash va adminlarni ko'tarish huquqlarini
    so'raydi — yuklovchi botga bularning bittasi ham kerak emas, va ortiqcha
    so'rov sotuvdagi eng noqulay lahzada savol tug'diradi.
    """

    async def test_asks_for_nothing(self, bot: Bot, telegram_state: TelegramState) -> None:
        await BotProfileService.sync_admin_rights(bot)

        sent = [m for m in telegram_state.sent if m.method == "setMyDefaultAdministratorRights"]
        assert sent, "huquqlar umuman o'rnatilmadi"
        for call in sent:
            raw = call.payload["rights"]
            rights = json.loads(raw) if isinstance(raw, str) else raw
            granted = [name for name, value in rights.items() if value is True]
            assert not granted, f"ortiqcha huquq so'raldi: {granted}"

        # Telegram guruh va kanal uchun alohida to'plam saqlaydi. Homiy botni
        # kanalga qo'shadi, ya'ni faqat guruhni o'rnatish yetarli emas.
        scopes = {str(call.payload.get("for_channels")) for call in sent}
        assert len(scopes) == 2, f"ikkala doira ham o'rnatilmadi: {scopes}"

    async def test_a_failure_does_not_stop_the_bot(
        self, bot: Bot, telegram_state: TelegramState
    ) -> None:
        telegram_state.fail("setMyDefaultAdministratorRights", code=400, description="Bad")
        await BotProfileService.sync_admin_rights(bot)
