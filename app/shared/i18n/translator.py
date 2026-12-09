"""Matnlarni tilga qarab tanlaydi.

Til tanlash tartibi:

1. Foydalanuvchi profilida saqlangan til
2. Telegram mijozi bergan til (`language_code`)
3. `ui.default_language` sozlamasi

Barcha bosqichlar `ui.available_languages` bilan cheklanadi — admin tilni
ro'yxatdan olib tashlasa, u darhol taklif qilinmay qoladi.
"""

from __future__ import annotations

import re
from typing import Any

import structlog

from app.modules.settings.infrastructure.service import SettingsService
from app.shared.i18n.catalog import CATALOG, FALLBACK_LANGUAGE

logger = structlog.get_logger(__name__)


class Translator:
    """Kalit bo'yicha matn qaytaradi."""

    def __init__(self, settings: SettingsService) -> None:
        self._settings = settings

    async def available(self) -> list[str]:
        """Hozir yoqilgan tillar (katalogda bor bo'lganlari)."""
        configured = await self._settings.get_list("ui.available_languages")
        return [code for code in configured if code in CATALOG] or [FALLBACK_LANGUAGE]

    async def resolve(
        self, *, user_language: str | None = None, client_language: str | None = None
    ) -> str:
        """Foydalanuvchi uchun til kodini aniqlaydi."""
        allowed = await self.available()

        if user_language in allowed:
            return str(user_language)

        # Telegram ilovasining tili — bozorda telefonlar ko'pincha ruscha
        # yoki inglizcha sotiladi, ya'ni bu qiymat foydalanuvchining o'qish
        # afzalligidan ko'ra qurilma sozlamasini aks ettirishi mumkin.
        # Shuning uchun u TANLOV o'rnini bosmaydi: `/start` baribir
        # so'raydi va tanlangan til yuqorida ustun turadi.
        #
        # Lekin til so'ralmagan yo'llar ham bor — guruh, inline rejim,
        # to'g'ridan-to'g'ri tashlangan havola. U yerda tanlov yo'q, ya'ni
        # tanlov o'rniga qo'yilmayapti; tanlov bo'lmaganda esa ruscha
        # klientga o'zbekcha javob berishdan ko'ra ruscha javob yaxshiroq.
        #
        # Telegram `ru-RU` kabi qiymat berishi mumkin.
        if client_language and await self._settings.get_bool("ui.follow_client_language"):
            base = client_language.split("-", 1)[0].lower()
            if base in allowed:
                return base

        default = await self._settings.get_str("ui.default_language")
        if default in allowed:
            return default
        return allowed[0]

    def get(self, key: str, language: str, /, **params: Any) -> str:
        """Matnni qaytaradi va parametrlarni o'rniga qo'yadi.

        Kalit topilmasa zaxira tilga, u ham bo'lmasa kalitning o'ziga
        qaytiladi — foydalanuvchi hech qachon bo'sh xabar ko'rmasligi kerak.
        """
        entries = CATALOG.get(language) or CATALOG[FALLBACK_LANGUAGE]
        template = entries.get(key)

        if template is None:
            template = CATALOG[FALLBACK_LANGUAGE].get(key)
            if template is None:
                logger.warning("translation_key_missing", key=key)
                return key

        if not params:
            return _warn_if_templated(key, template)

        try:
            return _warn_if_templated(key, template.format(**params))
        except (KeyError, IndexError) as exc:
            # Shablon parametri yetishmasa xabar umuman ketmay qolmasin.
            logger.warning("translation_template_unfilled", key=key, error=str(exc))
            return template

    async def for_user(
        self, *, user_language: str | None = None, client_language: str | None = None
    ) -> BoundTranslator:
        """Tili aniqlangan tarjimon qaytaradi."""
        language = await self.resolve(user_language=user_language, client_language=client_language)
        return BoundTranslator(self, language)


class BoundTranslator:
    """Bitta tilga bog'langan tarjimon — handler'larda qulay."""

    __slots__ = ("_translator", "language")

    def __init__(self, translator: Translator, language: str) -> None:
        self._translator = translator
        self.language = language

    def __call__(self, key: str, /, **params: Any) -> str:
        """`t("start.greeting", name="Ali")` ko'rinishida ishlatiladi."""
        return self._translator.get(key, self.language, **params)


_PLACEHOLDER = re.compile(r"\{[a-z_]+\}")


def _warn_if_templated(key: str, text: str) -> str:
    """To'ldirilmagan shablon foydalanuvchiga ketayotganini logga yozadi.

    `str.format()` notanish kalitni xato bermasdan joyida qoldiradi, handler
    esa parametr bermasa umuman chaqirilmaydi — ikkala holda ham odam
    xabarda `{platforms}` so'zini ko'radi.
    """
    leftover = _PLACEHOLDER.findall(text)
    if leftover:
        logger.warning("translation_template_unfilled", key=key, leftover=", ".join(leftover))
    return text
