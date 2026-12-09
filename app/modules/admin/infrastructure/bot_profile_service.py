"""Telegram tomonidagi bot yuzi.

Buyruqlar menyusi, tavsif va menyu tugmasi — bularning hammasi Telegram
serverida saqlanadi, bizning bazada emas. Ular hech qachon o'rnatilmagan
bo'lsa, foydalanuvchi "/" bosganda bo'sh ro'yxat ko'radi va botning
imkoniyatlari haqida bilishning yo'li qolmaydi.

Sinxronlash ishga tushishda bajariladi: Telegram qiymatlarni saqlab qoladi,
ya'ni har safar yuborish shart emas, lekin bu eng ishonchli joy — matn
o'zgarsa keyingi restartda yetkaziladi.
"""

from __future__ import annotations

import structlog
from aiogram import Bot
from aiogram.types import (
    BotCommand,
    BotCommandScopeChat,
    BotCommandScopeDefault,
    ChatAdministratorRights,
)

from app.shared.i18n.catalog import FALLBACK_LANGUAGE
from app.shared.i18n.translator import Translator

logger = structlog.get_logger(__name__)

#: BotFather → Edit Name. Telegram limiti 64 belgi.
BOT_DISPLAY_NAME = "TezSaver — YouTube · Instagram video downloader"

__all__ = ["ADMIN_COMMANDS", "BOT_DISPLAY_NAME", "USER_COMMANDS", "BotProfileService"]

#: Foydalanuvchi menyusi. Tartib muhim — Telegram ro'yxatni shu ketma-ketlikda
#: ko'rsatadi, ya'ni eng ko'p kerak bo'ladigani yuqorida turishi kerak.
USER_COMMANDS: tuple[str, ...] = (
    "start",
    "help",
    "dl",
    "tarix",
    "taklif",
    "sozlamalar",
    "pro",
)

#: Admin buyruqlari faqat admin chatida ko'rinadi (`BotCommandScopeChat`).
#: Tavsiflar o'zbekcha: admin ekranlari ham shu tilda.
ADMIN_COMMANDS: dict[str, str] = {
    "admin": "Admin paneli",
    "qaytarish": "Stars to'lovini qaytarish",
    "homiylar": "Homiylar ro'yxati",
    "homiy_qoshish": "Yangi homiy qo'shish",
    "kanal_qoshish": "Homiyga kanal biriktirish",
    "kanal_rejimi": "Kirish so'rovlari rejimi",
    "slot_ijara": "Slot ijaraga berish",
    "slot_hisobot": "Slot bo'yicha hisobot",
    "reklama": "Reklama tarqatish",
}


class BotProfileService:
    """Telegram'dagi buyruqlar menyusini bot bilan moslashtiradi."""

    def __init__(self, translator: Translator) -> None:
        self._translator = translator

    async def sync_profile(self, bot: Bot) -> None:
        """Bot nomi va tavsiflarini sinxronlashtiradi.

        `name` — chat ro'yxati va qidiruvdagi ko'rinadigan nom.
        `description` — foydalanuvchi botni birinchi marta ochganda, Start
        tugmasidan yuqorida ko'rinadigan yagona matn. `short_description` —
        profil ostida va qidiruv natijasida.

        Ikkalasi ham bo'sh bo'lsa bot tashlab ketilgandek ko'rinadi, va odam
        Start bosishdan oldin nima olishini bilmaydi.
        """
        # Telegram nom o'zgartirishni qattiq cheklaydi (kuzatildi: 21 soat
        # kutish), shuning uchun avval solishtiriladi. Aks holda har restart
        # ogohlantirish yozardi va hech narsa o'zgarmasdi.
        try:
            current = (await bot.me()).first_name
            if current != BOT_DISPLAY_NAME:
                await bot.set_my_name(name=BOT_DISPLAY_NAME)
                logger.info("bot_name_updated", name=BOT_DISPLAY_NAME)
        except Exception as exc:  # pragma: no cover — Telegram tomonidagi nosozlik
            logger.warning("bot_name_update_failed", error=str(exc))
        try:
            for language in [*await self._translator.available(), None]:
                code = language or FALLBACK_LANGUAGE
                await bot.set_my_description(
                    description=self._translator.get("profile.description", code),
                    language_code=language,
                )
                await bot.set_my_short_description(
                    short_description=self._translator.get("profile.short_description", code),
                    language_code=language,
                )
        except Exception as exc:  # pragma: no cover — Telegram tomonidagi nosozlik
            logger.warning("bot_description_update_failed", error=str(exc))
            return
        logger.info("bot_description_updated")

    async def sync_commands(self, bot: Bot, *, admin_ids: list[int]) -> None:
        """Menyuni har til uchun va adminlar uchun alohida o'rnatadi.

        Xatolik yuklashni to'xtatmaydi: menyusiz bot ham ishlaydi, faqat
        noqulay bo'ladi.
        """
        try:
            languages = await self._translator.available()
            for language in languages:
                await bot.set_my_commands(
                    self._user_commands(language),
                    scope=BotCommandScopeDefault(),
                    language_code=language,
                )
            # Tilsiz ro'yxat — Telegram tarjimasi topilmaganda shuni beradi.
            await bot.set_my_commands(
                self._user_commands(FALLBACK_LANGUAGE), scope=BotCommandScopeDefault()
            )

            admin_menu = [
                BotCommand(command=name, description=text) for name, text in ADMIN_COMMANDS.items()
            ]
            for admin_id in admin_ids:
                await bot.set_my_commands(
                    self._user_commands(FALLBACK_LANGUAGE) + admin_menu,
                    scope=BotCommandScopeChat(chat_id=admin_id),
                )
        except Exception as exc:  # pragma: no cover — Telegram tomonidagi nosozlik
            logger.warning("commands_menu_update_failed", error=str(exc))
            return
        logger.info("commands_menu_updated", admins_count=len(admin_ids))

    @staticmethod
    async def sync_admin_rights(bot: Bot) -> None:
        """Kanalga qo'shilganda so'raladigan huquqlarni bo'shatadi.

        Sukut bo'yicha Telegram story joylash, adminlarni ko'tarish va
        ma'lumotni o'zgartirish huquqlarini so'raydi. Yuklovchi botga
        bularning bittasi ham kerak emas: a'zolikni o'qish uchun **admin
        bo'lishning o'zi** kifoya — sinov kanalida tasdiqlangan, va
        `approveChatJoinRequest` ham oddiy admin huquqi bilan ishlagan.

        Homiy botni kanaliga qo'shayotganda aynan shu ro'yxatni ko'radi.
        Ortiqcha huquq so'rash sotuvdagi eng noqulay lahzada savol tug'diradi.
        """
        # Telegram ikkita alohida to'plam saqlaydi: guruh va kanal uchun.
        # Homiy botni aynan **kanalga** qo'shadi, ya'ni faqat birinchisini
        # o'rnatish yetarli emas — ikkinchisi eski holida qolardi.
        try:
            for for_channels in (False, True):
                await bot.set_my_default_administrator_rights(
                    for_channels=for_channels,
                    rights=ChatAdministratorRights(
                        is_anonymous=False,
                        can_manage_chat=False,
                        can_delete_messages=False,
                        can_manage_video_chats=False,
                        can_restrict_members=False,
                        can_promote_members=False,
                        can_change_info=False,
                        can_invite_users=False,
                        can_post_stories=False,
                        can_edit_stories=False,
                        can_delete_stories=False,
                        can_send_welcome_messages=False,
                    ),
                )
        except Exception as exc:  # pragma: no cover — Telegram tomonidagi nosozlik
            logger.warning("default_admin_rights_update_failed", error=str(exc))
            return
        logger.info("default_admin_rights_cleared")

    def _user_commands(self, language: str) -> list[BotCommand]:
        """Bitta til uchun foydalanuvchi menyusi."""
        return [
            BotCommand(command=name, description=self._translator.get(f"cmd.{name}", language))
            for name in USER_COMMANDS
        ]
