"""Ishga tushish ketma-ketligi.

`run()` ni sinab bo'lmaydi — u haqiqiy `.env` ni o'qiydi va polling
boshlaydi. Undan ajratilgan `startup()` esa haqiqiy baza, Redis va Telegram
serveri bilan to'liq tekshiriladi: shu sessiyada uch marta ishga tushish
ulanishidagi nuqson jimgina o'tib ketgan edi.
"""

from __future__ import annotations

import pytest
from aiogram import Bot

from app.infrastructure.container import Container
from app.main import startup
from app.modules.admin.infrastructure.bot_profile_service import ADMIN_COMMANDS, USER_COMMANDS
from app.shared.config.settings import BootstrapSettings
from tests.conftest import BOOTSTRAP_ADMIN_ID
from tests.support.telegram_server import TelegramState

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


class TestStartupSequence:
    async def test_tables_exist_afterwards(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Jadvalsiz bot ko'tariladi-yu, birinchi xabarda yiqiladi."""
        await startup(bootstrap_settings, bot, container)

        user = await container.users.get_or_create(770_001)
        assert user.id is not None

    async def test_command_menu_is_published(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Menyu ishga tushishda o'rnatiladi — boshqa joyda o'rnatilmaydi."""
        telegram_state.sent.clear()
        await startup(bootstrap_settings, bot, container)

        calls = [m for m in telegram_state.sent if m.method == "setMyCommands"]
        assert calls, "buyruqlar menyusi o'rnatilmadi"
        published = " ".join(str(call.payload.get("commands", "")) for call in calls)
        for command in USER_COMMANDS:
            assert command in published, f"/{command} menyuda yo'q"

    async def test_admin_gets_the_admin_menu(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Admin buyruqlari faqat admin chatida ko'rinishi kerak."""
        telegram_state.sent.clear()
        await startup(bootstrap_settings, bot, container)

        scoped = [
            m
            for m in telegram_state.sent
            if m.method == "setMyCommands" and str(BOOTSTRAP_ADMIN_ID) in str(m.payload)
        ]
        assert scoped, "admin uchun alohida ro'yxat yuborilmadi"
        assert "qaytarish" in str(scoped[-1].payload), ADMIN_COMMANDS

    async def test_profile_and_rights_are_synced(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Tavsif Start bosilmasdan oldin ko'rinadigan yagona ekran.

        Huquqlar esa **ikkala** scope uchun bo'shatilishi kerak: birinchi
        urinishda faqat guruh tozalangan, kanal huquqlari o'z holicha
        qolgan edi.
        """
        telegram_state.sent.clear()
        await startup(bootstrap_settings, bot, container)

        methods = [m.method for m in telegram_state.sent]
        assert "setMyDescription" in methods
        assert "setMyShortDescription" in methods

        rights = [m for m in telegram_state.sent if m.method == "setMyDefaultAdministratorRights"]
        assert len(rights) == 2, f"ikkala scope kutilgan edi: {rights}"
        scopes = {str(call.payload.get("for_channels", "")).lower() for call in rights}
        assert scopes == {"true", "false"}, scopes

    async def test_running_twice_is_safe(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Qayta ishga tushish kunda bir necha marta sodir bo'ladi."""
        await startup(bootstrap_settings, bot, container)
        await startup(bootstrap_settings, bot, container)

        user = await container.users.get_or_create(770_002)
        assert user.id is not None

    async def test_dynamic_admins_reach_the_menu(
        self,
        bootstrap_settings: BootstrapSettings,
        bot: Bot,
        container: Container,
        telegram_state: TelegramState,
    ) -> None:
        """Sozlamaga qo'shilgan admin ham buyruqlarni ko'rishi kerak."""
        await create_all_and_set(container, 555_777)
        telegram_state.sent.clear()

        await startup(bootstrap_settings, bot, container)
        assert any(
            m.method == "setMyCommands" and "555777" in str(m.payload) for m in telegram_state.sent
        ), "dinamik admin menyusiz qoldi"


async def create_all_and_set(container: Container, admin_id: int) -> None:
    """Sozlamaga dinamik admin qo'shadi."""
    await container.settings.set("service.admin_ids", [admin_id])
