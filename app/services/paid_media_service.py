"""Faylni Stars evaziga ochish.

Uchta kirish nuqtasi bir xil mexanizmga olib keladi: homiy gate'ini chetlab
o'tish, bepul sifat shiftidan yuqorisi, va kunlik limit tugagani. Har uchalasi
bitta savolni beradi — "hozir bepul olib bo'lmaydi, to'lab olasizmi?".

`sendPaidMedia` faylni blur bilan yuboradi va to'lovdan keyin o'sha joyda
ochadi, ya'ni to'lovdan keyin qayta yuborish kerak emas. Buning evaziga fayl
sotuvdan **oldin** yuklangan bo'lishi shart — shuning uchun narx keshdagi
fayl uchun nolga teng, yangi fayl uchun esa yuklash xarajati.
"""

from __future__ import annotations

from app.modules.settings.infrastructure.service import SettingsService

__all__ = ["PaidMediaService"]


#: `1080p` → 1080. Sifat nomlari reyestrda satr bo'lib saqlanadi.
def _height(quality: str) -> int:
    digits = "".join(ch for ch in quality if ch.isdigit())
    return int(digits) if digits else 0


class PaidMediaService:
    """Qaysi fayl pullik va qancha turishini hal qiladi."""

    def __init__(self, settings: SettingsService) -> None:
        self._settings = settings

    async def price(self) -> int:
        """Bitta faylning Stars narxi; 0 bo'lsa sotuv o'chiq."""
        return max(0, await self._settings.get_int("payments.paid_media_stars"))

    async def is_enabled(self) -> bool:
        """Stars evaziga sotuv umuman yoqilganmi?"""
        return await self.price() > 0

    async def requires_payment(self, quality: str, *, is_pro: bool) -> bool:
        """Shu sifat bepul foydalanuvchi uchun pullikmi?

        PRO obunachi hech qachon to'lamaydi — u allaqachon to'lagan. Audio
        ham bepul: shift video sifatlari haqida.
        """
        if is_pro or not await self.is_enabled():
            return False
        ceiling = (await self._settings.get_str("payments.free_quality_ceiling")).strip()
        if not ceiling:
            return False
        requested = _height(quality)
        return requested > 0 and requested > _height(ceiling)
