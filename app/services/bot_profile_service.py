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

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault
from loguru import logger

from app.i18n.catalog import FALLBACK_LANGUAGE
from app.i18n.translator import Translator

__all__ = ["ADMIN_COMMANDS", "USER_COMMANDS", "BotProfileService"]

#: Foydalanuvchi menyusi. Tartib muhim — Telegram ro'yxatni shu ketma-ketlikda
#: ko'rsatadi, ya'ni eng ko'p kerak bo'ladigani yuqorida turishi kerak.
USER_COMMANDS: tuple[str, ...] = ("start", "help", "tarix", "sozlamalar", "pro")

#: Admin buyruqlari faqat admin chatida ko'rinadi (`BotCommandScopeChat`).
#: Tavsiflar o'zbekcha: admin ekranlari ham shu tilda.
ADMIN_COMMANDS: dict[str, str] = {
    "admin": "Admin paneli",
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
        """Bot tavsiflarini har til uchun o'rnatadi.

        `description` — foydalanuvchi botni birinchi marta ochganda, Start
        tugmasidan yuqorida ko'rinadigan yagona matn. `short_description` —
        profil ostida va qidiruv natijasida.

        Ikkalasi ham bo'sh bo'lsa bot tashlab ketilgandek ko'rinadi, va odam
        Start bosishdan oldin nima olishini bilmaydi.
        """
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
            logger.warning("Bot tavsifi o'rnatilmadi: {}", exc)
            return
        logger.info("Bot tavsifi o'rnatildi")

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
            logger.warning("Buyruqlar menyusi o'rnatilmadi: {}", exc)
            return
        logger.info("Buyruqlar menyusi o'rnatildi ({} admin)", len(admin_ids))

    def _user_commands(self, language: str) -> list[BotCommand]:
        """Bitta til uchun foydalanuvchi menyusi."""
        return [
            BotCommand(command=name, description=self._translator.get(f"cmd.{name}", language))
            for name in USER_COMMANDS
        ]
