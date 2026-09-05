"""Loyihaning xatolik ierarxiyasi.

Har bir xatolik foydalanuvchiga ko'rsatiladigan matn kalitiga ega bo'lishi
mumkin (`message_key`) — matnning o'zi i18n katalogidan olinadi, shuning
uchun bu yerda hech qanday foydalanuvchi matni hardcode qilinmaydi.
"""

from __future__ import annotations

from typing import Any


class TezSaverError(Exception):
    """Barcha loyiha xatoliklarining asosi."""

    message_key: str = "error.unknown"

    def __init__(self, detail: str = "", **context: Any) -> None:
        super().__init__(detail or self.message_key)
        self.detail = detail
        self.context = context


class ConfigurationError(TezSaverError):
    """Bootstrap sozlamalari noto'g'ri yoki to'liq emas."""

    message_key = "error.configuration"


class SettingNotRegisteredError(TezSaverError):
    """So'ralgan sozlama reyestrda e'lon qilinmagan."""

    message_key = "error.setting_unknown"


class SettingValidationError(TezSaverError):
    """Sozlamaga berilgan qiymat validatsiyadan o'tmadi."""

    message_key = "error.setting_invalid"


class ExtractorError(TezSaverError):
    """Media ajratishda umumiy xatolik."""

    message_key = "error.extract_failed"


class UnsupportedUrlError(ExtractorError):
    """Havola hech bir qo'llab-quvvatlanadigan platformaga tegishli emas."""

    message_key = "error.unsupported_url"


class MediaNotFoundError(ExtractorError):
    """Media mavjud emas, o'chirilgan yoki yopiq akkauntda."""

    message_key = "error.media_not_found"


class MediaTooLargeError(ExtractorError):
    """Fayl ruxsat etilgan hajmdan katta."""

    message_key = "error.media_too_large"


class NoDiskSpaceError(ExtractorError):
    """Diskda yuklash uchun yetarli bo'sh joy yo'q."""

    message_key = "error.no_disk_space"


class RateLimitedError(TezSaverError):
    """Foydalanuvchi so'rov chastotasi chegarasidan oshdi."""

    message_key = "error.rate_limited"


class DailyLimitReachedError(TezSaverError):
    """Kunlik yuklash limiti tugadi."""

    message_key = "error.daily_limit"


class ConcurrencyLimitError(TezSaverError):
    """Bir vaqtda ruxsat etilgan vazifalar soni oshdi."""

    message_key = "error.concurrency_limit"


class BotBusyError(ConcurrencyLimitError):
    """Butun bot bo'yicha chegara to'ldi.

    `ConcurrencyLimitError` dan meros oladi, ya'ni uni tutadigan joylar
    o'zgarishsiz ishlaydi. Ammo xabar boshqacha: foydalanuvchida umuman
    yuklash bo'lmasligi mumkin — bot band.
    """

    message_key = "error.bot_busy"


class SubscriptionRequiredError(TezSaverError):
    """Homiy kanallariga obuna bo'lish talab qilinadi."""

    message_key = "error.subscription_required"


class PaymentError(TezSaverError):
    """To'lovni qayta ishlashda xatolik."""

    message_key = "error.payment_failed"
