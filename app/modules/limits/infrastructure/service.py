"""Foydalanuvchi limitlari: kunlik miqdor, parallel vazifalar va so'rov chastotasi.

Barcha chegaralar `SettingsService` dan **ish vaqtida** o'qiladi — admin
ularni botni qayta ishga tushirmasdan o'zgartira oladi (ADR-018).

Hisoblash Redis'da olib boriladi: qiymatlar tez eskiradi va bazaga yozish
ortiqcha yuk beradi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import TracebackType

from redis.asyncio import Redis

from app.modules.settings.infrastructure.service import SettingsService
from app.shared.core.errors import (
    BotBusyError,
    ConcurrencyLimitError,
    DailyLimitReachedError,
    RateLimitedError,
)

_DAILY_KEY = "limit:daily:{user_id}:{day}"
#: Guruh hisoblagichi — shaxsiydan alohida, chunki bir odam bir necha
#: guruhda bo'lishi va bir guruhda bir necha odam bo'lishi mumkin.
_GROUP_DAILY_KEY = "limit:group:{chat_id}:{day}"
_CONCURRENT_KEY = "limit:jobs:{user_id}"
#: Butun bot bo'yicha bir vaqtdagi vazifalar hisoblagichi.
_GLOBAL_CONCURRENT_KEY = "limit:jobs:global"
_RATE_KEY = "limit:rate:{user_id}"

#: Parallel vazifa hisoblagichining xavfsizlik muddati. Jarayon halok bo'lsa
#: hisoblagich abadiy qolib ketmasligi uchun kerak (chaos-chidamlilik).
_CONCURRENCY_TTL_SECONDS = 3600


@dataclass(frozen=True, slots=True)
class LimitStatus:
    """Foydalanuvchining joriy limit holati."""

    is_pro: bool
    daily_used: int
    daily_limit: int
    concurrent_used: int
    concurrent_limit: int

    @property
    def daily_remaining(self) -> int | None:
        """Bugun qolgan yuklashlar soni; limitsiz bo'lsa `None`."""
        if self.daily_limit == 0:
            return None
        return max(0, self.daily_limit - self.daily_used)


class LimitService:
    """Limitlarni tekshiradi va hisoblagichlarni yuritadi."""

    def __init__(self, redis: Redis, settings: SettingsService) -> None:
        self._redis = redis
        self._settings = settings

    # ------------------------------------------------------------------ o'qish

    async def status(self, user_id: int, *, is_pro: bool) -> LimitStatus:
        """Foydalanuvchining joriy holatini qaytaradi."""
        daily_limit = await self._daily_limit(is_pro=is_pro)
        concurrent_limit = await self._concurrent_limit(is_pro=is_pro)
        used = await self._redis.get(self._daily_key(user_id))
        running = await self._redis.get(_CONCURRENT_KEY.format(user_id=user_id))
        return LimitStatus(
            is_pro=is_pro,
            daily_used=int(used or 0),
            daily_limit=daily_limit,
            concurrent_used=int(running or 0),
            concurrent_limit=concurrent_limit,
        )

    # ---------------------------------------------------------------- tekshirish

    async def check_rate(self, user_id: int) -> None:
        """So'rovlar orasidagi minimal intervalni tekshiradi.

        Raises:
            RateLimitedError: oldingi so'rovdan juda kam vaqt o'tgan.
        """
        window = await self._settings.get_float("limits.rate_limit_seconds")
        if window <= 0:
            return
        key = _RATE_KEY.format(user_id=user_id)
        # `SET key 1 NX PX <ms>` — atomik: faqat kalit yo'q bo'lsa o'rnatiladi.
        acquired = await self._redis.set(key, "1", px=int(window * 1000), nx=True)
        if not acquired:
            retry_ms = await self._redis.pttl(key)
            raise RateLimitedError(
                "so'rovlar juda tez-tez",
                user_id=user_id,
                retry_after=max(0.0, retry_ms / 1000) if retry_ms and retry_ms > 0 else window,
            )

    async def check_daily(self, user_id: int, *, is_pro: bool, bonus: int = 0) -> None:
        """Kunlik limitni tekshiradi (hisoblagichni oshirmaydi).

        `bonus` — takliflardan qo'shilgan yuklashlar. Chaqiruvchi uzatadi,
        chunki u foydalanuvchini allaqachon o'qigan; bu yerda baza yo'q.

        Raises:
            DailyLimitReachedError: bugungi limit tugagan.
        """
        limit = await self._daily_limit(is_pro=is_pro, bonus=bonus)
        if limit == 0:
            return
        used = int(await self._redis.get(self._daily_key(user_id)) or 0)
        if used >= limit:
            raise DailyLimitReachedError(
                "kunlik limit tugadi", user_id=user_id, used=used, limit=limit
            )

    # --------------------------------------------------------------- hisoblash

    async def consume_daily(self, user_id: int, *, is_pro: bool, bonus: int = 0) -> int:
        """Kunlik hisoblagichni bittaga oshiradi va yangi qiymatni qaytaradi.

        Raises:
            DailyLimitReachedError: oshirilgandan keyin limitdan oshib ketsa.
        """
        limit = await self._daily_limit(is_pro=is_pro, bonus=bonus)
        key = self._daily_key(user_id)
        # Oshirish va muddat o'rnatish bitta yuborishda — poyga holati bo'lmasin.
        pipe = self._redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, self._seconds_until_midnight(), nx=True)
        used, _ = await pipe.execute()
        if limit and int(used) > limit:
            await self._redis.decr(key)
            raise DailyLimitReachedError(
                "kunlik limit tugadi", user_id=user_id, used=limit, limit=limit
            )
        return int(used)

    async def consume_group_daily(self, chat_id: int) -> int:
        """Guruh hisoblagichini oshiradi va yangi qiymatni qaytaradi.

        Shaxsiy limitdan alohida: guruhda havola tashlagan har odam o'z
        kunlik limitiga ega, lekin guruhning o'zi ham cheklanadi — aks
        holda bitta faol guruh butun quvvatni egallab olishi mumkin.

        Raises:
            DailyLimitReachedError: guruh limiti tugagan bo'lsa.
        """
        limit = await self._settings.get_int("limits.group_daily_downloads")
        if limit <= 0:
            return 0
        key = _GROUP_DAILY_KEY.format(chat_id=chat_id, day=datetime.now(UTC).strftime("%Y%m%d"))
        pipe = self._redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, self._seconds_until_midnight(), nx=True)
        used, _ = await pipe.execute()
        if int(used) > limit:
            await self._redis.decr(key)
            raise DailyLimitReachedError(
                "guruh kunlik limiti tugadi", user_id=chat_id, used=limit, limit=limit
            )
        return int(used)

    async def refund_daily(self, user_id: int) -> None:
        """Hisoblagichni qaytaradi (yuklash muvaffaqiyatsiz tugaganda)."""
        key = self._daily_key(user_id)
        current = await self._redis.get(key)
        if current is not None and int(current) > 0:
            await self._redis.decr(key)

    # --------------------------------------------------- parallel vazifa qulfi

    def job_slot(self, user_id: int, *, is_pro: bool) -> JobSlot:
        """Parallel vazifa uchun kontekst menejeri qaytaradi."""
        return JobSlot(self, user_id, is_pro=is_pro)

    async def acquire_job(self, user_id: int, *, is_pro: bool) -> None:
        """Parallel vazifa o'rnini band qiladi.

        Raises:
            ConcurrencyLimitError: bir vaqtdagi vazifalar chegarasi to'ldi.
        """
        limit = await self._concurrent_limit(is_pro=is_pro)
        key = _CONCURRENT_KEY.format(user_id=user_id)
        pipe = self._redis.pipeline()
        pipe.incr(key)
        # `nx=True` kunlik hisoblagichdagi bilan bir xil sababdan: muddat faqat
        # kalit birinchi yaratilganda qo'yiladi. Aks holda RAD ETILGAN so'rov
        # ham muddatni uzaytirar edi — jarayon ish ustida o'lib hisoblagich
        # osilib qolsa, u hech qachon tarqamas va odam abadiy bloklanardi.
        pipe.expire(key, _CONCURRENCY_TTL_SECONDS, nx=True)
        running, _ = await pipe.execute()
        if int(running) > limit:
            await self._redis.decr(key)
            raise ConcurrencyLimitError(
                "bir vaqtda ruxsat etilgan vazifalar soni oshdi",
                user_id=user_id,
                running=limit,
                limit=limit,
            )

        # Foydalanuvchi chegarasi umumiy yukni cheklamaydi: har biri bittadan
        # so'ragan 500 kishi 500 ta parallel yuklash beradi. Yagona to'siq
        # Python'ning standart thread pool'i edi — ya'ni tasodifiy.
        global_limit = await self._settings.get_int("limits.global_concurrent_jobs")
        pipe = self._redis.pipeline()
        pipe.incr(_GLOBAL_CONCURRENT_KEY)
        pipe.expire(_GLOBAL_CONCURRENT_KEY, _CONCURRENCY_TTL_SECONDS, nx=True)
        total, _ = await pipe.execute()
        if int(total) > global_limit:
            await self._redis.decr(_GLOBAL_CONCURRENT_KEY)
            await self.release_job(user_id)
            raise BotBusyError(
                "bot hozir band",
                user_id=user_id,
                running=int(total) - 1,
                limit=global_limit,
            )

    async def release_global_job(self) -> None:
        """Umumiy hisoblagichdan bitta o'rinni bo'shatadi."""
        current = await self._redis.get(_GLOBAL_CONCURRENT_KEY)
        if current is None:
            return
        if int(current) <= 1:
            await self._redis.delete(_GLOBAL_CONCURRENT_KEY)
        else:
            await self._redis.decr(_GLOBAL_CONCURRENT_KEY)

    async def release_job(self, user_id: int) -> None:
        """Band qilingan o'rinni bo'shatadi. Har doim chaqirilishi shart."""
        key = _CONCURRENT_KEY.format(user_id=user_id)
        current = await self._redis.get(key)
        if current is None:
            return
        if int(current) <= 1:
            await self._redis.delete(key)
        else:
            await self._redis.decr(key)

    async def reset(self, user_id: int) -> None:
        """Foydalanuvchining barcha hisoblagichlarini tozalaydi (admin uchun)."""
        await self._redis.delete(
            self._daily_key(user_id),
            _CONCURRENT_KEY.format(user_id=user_id),
            _RATE_KEY.format(user_id=user_id),
        )

    # ----------------------------------------------------------------- ichki

    async def _daily_limit(self, *, is_pro: bool, bonus: int = 0) -> int:
        key = "limits.pro_daily_downloads" if is_pro else "limits.free_daily_downloads"
        limit = await self._settings.get_int(key)
        # Chegarasiz limit (0) bonus bilan ham chegarasiz qoladi.
        if limit == 0 or bonus <= 0:
            return limit
        cap = await self._settings.get_int("limits.referral_bonus_cap")
        return limit + (min(bonus, cap) if cap > 0 else bonus)

    async def _concurrent_limit(self, *, is_pro: bool) -> int:
        key = "limits.pro_concurrent_jobs" if is_pro else "limits.free_concurrent_jobs"
        return await self._settings.get_int(key)

    @staticmethod
    def _daily_key(user_id: int) -> str:
        return _DAILY_KEY.format(user_id=user_id, day=datetime.now(UTC).strftime("%Y%m%d"))

    @staticmethod
    def _seconds_until_midnight() -> int:
        """Kunlik hisoblagich yarim tunda o'z-o'zidan tozalanishi uchun."""
        now = datetime.now(UTC)
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return max(1, int((midnight - now).total_seconds()))


class JobSlot:
    """Parallel vazifa o'rni uchun kontekst menejeri.

    Blokdan qanday chiqilishidan qat'i nazar o'rin bo'shatiladi — jarayon
    xato bilan tugasa ham hisoblagich osilib qolmaydi.
    """

    def __init__(self, service: LimitService, user_id: int, *, is_pro: bool) -> None:
        self._service = service
        self._user_id = user_id
        self._is_pro = is_pro

    async def __aenter__(self) -> JobSlot:
        await self._service.acquire_job(self._user_id, is_pro=self._is_pro)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # Ikkala hisoblagich ham bo'shatiladi. `acquire_job` umumiy chegaraga
        # urilib xato bersa, u foydalanuvchi o'rnini o'zi qaytargan bo'ladi va
        # bu yergacha yetib kelinmaydi.
        await self._service.release_global_job()
        await self._service.release_job(self._user_id)
