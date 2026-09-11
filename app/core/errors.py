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
    #: Qayta urinish yordam berishi mumkinmi.
    #:
    #: Yopiq post qayta urinishda ham yopiq qoladi — ishlamaydigan tugma
    #: yo'q tugmadan yomonroq. Shuning uchun tugma faqat vaqtinchalik
    #: sabablarda ko'rsatiladi: tarmoq, tezlik chegarasi, disk, bandlik.
    retriable: bool = False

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
    """Media ajratishda umumiy xatolik.

    Sabab aniqlanmagan — ya'ni tarmoq uzilishi ham bo'lishi mumkin, shuning
    uchun qayta urinish taklif qilinadi.
    """

    message_key = "error.extract_failed"
    retriable = True


class GeoBlockedError(ExtractorError):
    """Media shu mintaqada ko'rsatilmaydi."""

    message_key = "error.geo_blocked"
    retriable = False


class AuthRequiredError(ExtractorError):
    """Platforma tizimga kirishni yoki yosh tasdiqini talab qiladi."""

    message_key = "error.auth_required"
    retriable = False


class PlatformRateLimitError(ExtractorError):
    """Platformaning o'zi so'rovlarni cheklab qo'ydi."""

    message_key = "error.platform_rate_limit"
    retriable = True


class UnsupportedUrlError(ExtractorError):
    """Havola hech bir qo'llab-quvvatlanadigan platformaga tegishli emas."""

    message_key = "error.unsupported_url"
    # `ExtractorError` qayta urinishga ruxsat beradi, bu esa yo'q: tanilmagan
    # havola ikkinchi urinishda ham tanilmaydi.
    retriable = False


class InstagramAudioPageError(UnsupportedUrlError):
    """Instagram musiqa sahifasi (`/reels/audio/ID`) — media emas.

    Ilgari naqsh `audio` so'zini media ID deb olardi va HAMMA musiqa
    sahifasi bitta kesh kalitini bo'lishardi (2026-09-11 da topilgan).
    Anonim javobda audio asset ID yo'q — sahifadan yuklab bo'lmaydi.
    """

    message_key = "error.instagram_audio_page"


class MediaNotFoundError(ExtractorError):
    """Media mavjud emas, o'chirilgan yoki yopiq akkauntda."""

    message_key = "error.media_not_found"
    retriable = False


class MediaTooLargeError(ExtractorError):
    """Fayl ruxsat etilgan hajmdan katta."""

    message_key = "error.media_too_large"
    retriable = False


class NoDiskSpaceError(ExtractorError):
    """Diskda yuklash uchun yetarli bo'sh joy yo'q."""

    message_key = "error.no_disk_space"
    retriable = True


class NetworkUnreachableError(ExtractorError):
    """Manba serveriga umuman yetib borilmadi.

    Havola bilan bog'liq emas: ulanish uzildi, TLS qo'l siqishmadi yoki
    sahifa yuklanmadi. Shuning uchun "havolani tekshiring" xabari noto'g'ri
    bo'lardi — tekshiradigan narsa yo'q, kutish kerak.
    """

    message_key = "error.network"
    retriable = True


class JobTimeoutError(ExtractorError):
    """Yuklash `limits.job_timeout_seconds` dan uzoq davom etdi."""

    message_key = "error.job_timeout"
    retriable = True


class RateLimitedError(TezSaverError):
    """Foydalanuvchi so'rov chastotasi chegarasidan oshdi."""

    message_key = "error.rate_limited"
    retriable = True


class DailyLimitReachedError(TezSaverError):
    """Kunlik yuklash limiti tugadi."""

    message_key = "error.daily_limit"


class ConcurrencyLimitError(TezSaverError):
    """Bir vaqtda ruxsat etilgan vazifalar soni oshdi."""

    message_key = "error.concurrency_limit"
    retriable = True


class BotBusyError(ConcurrencyLimitError):
    """Butun bot bo'yicha chegara to'ldi.

    `ConcurrencyLimitError` dan meros oladi, ya'ni uni tutadigan joylar
    o'zgarishsiz ishlaydi. Ammo xabar boshqacha: foydalanuvchida umuman
    yuklash bo'lmasligi mumkin — bot band.
    """

    message_key = "error.bot_busy"


class PaymentError(TezSaverError):
    """To'lovni qayta ishlashda xatolik."""

    message_key = "error.payment_failed"
