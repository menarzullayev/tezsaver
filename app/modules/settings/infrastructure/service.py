"""Ish vaqtidagi sozlamalar xizmati.

Qiymat topish tartibi:

1. Jarayon ichidagi kesh (Redis'ga ham, bazaga ham murojaat qilmaydi)
2. `settings` jadvalidagi admin o'zgartirishi
3. `app.modules.settings.domain.registry` dagi boshlang'ich qiymat

Admin qiymatni o'zgartirganda Redis pub/sub orqali **barcha jarayonlar**
(bot, worker'lar) keshi darhol tozalanadi — qayta ishga tushirish shart emas.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from contextlib import suppress
from typing import Any

import structlog
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.settings.domain.registry import REGISTRY, SettingSpec, get_spec
from app.modules.settings.infrastructure.model import Setting
from app.shared.core.db import session_scope

logger = structlog.get_logger(__name__)

# Bootstrap konstantalari. Bularni dinamik qilib bo'lmaydi, chunki ular
# dinamik tizimning o'zini boshqaradi (tovuq va tuxum).
INVALIDATION_CHANNEL = "tezsaver:settings:invalidate"
LOCAL_CACHE_TTL_SECONDS = 30.0


class SettingsService:
    """Sozlamalarni o'qish va yozish uchun yagona nuqta."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        redis: Redis | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._redis = redis
        self._overrides: dict[str, str] = {}
        self._loaded_at: float = 0.0
        self._lock = asyncio.Lock()
        self._listener: asyncio.Task[None] | None = None

    # ---------------------------------------------------------------- o'qish

    async def get(self, key: str) -> Any:
        """Kalit bo'yicha amaldagi qiymatni qaytaradi."""
        spec = get_spec(key)
        await self._ensure_loaded()
        raw = self._overrides.get(key)
        if raw is None:
            return spec.copy_default()
        try:
            return spec.parse(raw)
        except Exception:
            # Bazadagi qiymat buzilgan bo'lsa xizmat to'xtamasligi kerak.
            logger.warning("setting_broken_using_default", key=key, raw=repr(raw))
            return spec.copy_default()

    async def get_int(self, key: str) -> int:
        return int(await self.get(key))

    async def get_float(self, key: str) -> float:
        return float(await self.get(key))

    async def get_bool(self, key: str) -> bool:
        return bool(await self.get(key))

    async def get_str(self, key: str) -> str:
        return str(await self.get(key))

    async def get_list(self, key: str) -> list[Any]:
        value = await self.get(key)
        return list(value)

    async def all_effective(self) -> dict[str, Any]:
        """Barcha sozlamalarning amaldagi qiymatlari.

        Admin paneli buni ishlatmaydi — u ekranni reyestrdan quradi.
        Yagona chaqiruvchi — deploymentdan keyingi smoke test: reyestrdagi
        har bir kalit haqiqatan qiymat qaytarishini tekshiradi.
        """
        await self._ensure_loaded()
        return {key: await self.get(key) for key in REGISTRY}

    async def overridden(self) -> list[str]:
        """Standartdan farq qiladigan kalitlar (tartiblangan).

        85 sozlamadan odatda bir nechtasigina o'zgartiriladi. Usiz "biz
        nimani o'zgartirganmiz?" degan savolga javob berish uchun admin
        panelning 11 toifasini qo'lda ochib chiqish kerak edi.

        Reyestrdan olib tashlangan eski kalitlar tushib qoladi: ular
        bazada qolishi mumkin, lekin panelda ko'rsatib bo'lmaydi.
        """
        await self._ensure_loaded()
        return sorted(key for key in self._overrides if key in REGISTRY)

    async def describe(self, key: str) -> dict[str, Any]:
        """Sozlama haqida to'liq ma'lumot: qiymat, standart, o'zgartirilganmi."""
        spec = get_spec(key)
        await self._ensure_loaded()
        return {
            "key": key,
            "value": await self.get(key),
            "default": spec.copy_default(),
            "is_overridden": key in self._overrides,
            "type": spec.type,
            "category": spec.category,
            "description": spec.description,
            "minimum": spec.minimum,
            "maximum": spec.maximum,
            "choices": spec.choices,
        }

    # ----------------------------------------------------------------- yozish

    async def set(self, key: str, value: Any, *, updated_by: int | None = None) -> Any:
        """Qiymatni o'rnatadi va barcha jarayonlarda keshni tozalaydi.

        Qiymat matn ko'rinishida berilsa avval tur bo'yicha aylantiriladi,
        so'ng validatsiyadan o'tkaziladi.
        """
        spec = get_spec(key)
        parsed = spec.parse(value) if isinstance(value, str) else value
        raw = spec.serialize(parsed)

        async with session_scope(self._session_factory) as session:
            existing = await session.get(Setting, key)
            if existing is None:
                session.add(Setting(key=key, value=raw, updated_by=updated_by))
            else:
                existing.value = raw
                existing.updated_by = updated_by

        await self._invalidate()
        logger.info("setting_changed", key=key, value=repr(parsed), updated_by=updated_by)
        return parsed

    async def reset(self, key: str, *, updated_by: int | None = None) -> Any:
        """O'zgartirishni bekor qilib, boshlang'ich qiymatga qaytaradi."""
        spec = get_spec(key)
        async with session_scope(self._session_factory) as session:
            await session.execute(delete(Setting).where(Setting.key == key))
        await self._invalidate()
        default = spec.copy_default()
        logger.info("setting_reset", key=key, updated_by=updated_by)
        return default

    async def reset_all(self, *, updated_by: int | None = None) -> None:
        """Barcha o'zgartirishlarni bekor qiladi.

        Admin panelida ATAYLAB tugma yo'q: bitta bosishda 76 sozlamani
        yo'qotib qo'yish — homiy slotlaridan tortib to'lov kalitlarigacha
        — qaytarib bo'lmaydigan xato bo'lardi. Kerak bo'lganda bazadan
        `DELETE FROM settings` bilan bajariladi va bot qayta ishga
        tushiriladi.
        """
        async with session_scope(self._session_factory) as session:
            await session.execute(delete(Setting))
        await self._invalidate()
        logger.warning("settings_reset_all", updated_by=updated_by)

    # ------------------------------------------------------------ invalidatsiya

    async def refresh(self) -> None:
        """Keshni majburan bazadan qayta o'qiydi."""
        async with self._lock:
            await self._load()

    def _is_fresh(self) -> bool:
        """Lokal kesh hali yaroqlimi? `_loaded_at == 0` invalidatsiyani bildiradi."""
        return (
            bool(self._loaded_at) and (time.monotonic() - self._loaded_at) < LOCAL_CACHE_TTL_SECONDS
        )

    async def _ensure_loaded(self) -> None:
        if self._is_fresh():
            return
        async with self._lock:
            # Qulfni kutayotgan paytda boshqa korutina yuklab bo'lgan bo'lishi mumkin.
            if self._is_fresh():
                return
            await self._load()

    async def _load(self) -> None:
        async with self._session_factory() as session:
            rows = (await session.execute(select(Setting))).scalars().all()
        self._overrides = {row.key: row.value for row in rows}
        self._loaded_at = time.monotonic()

    async def _invalidate(self) -> None:
        """Lokal keshni tozalaydi va boshqa jarayonlarga xabar beradi."""
        self._loaded_at = 0.0
        self._overrides = {}
        if self._redis is not None:
            try:
                await self._redis.publish(INVALIDATION_CHANNEL, "1")
            except Exception as exc:  # pragma: no cover — tarmoq xatosi
                logger.warning("settings_invalidation_publish_failed", error=str(exc))

    async def start_listener(self) -> None:
        """Boshqa jarayonlardagi o'zgarishlarni tinglashni boshlaydi."""
        if self._redis is None or self._listener is not None:
            return
        self._listener = asyncio.create_task(self._listen(), name="settings-invalidation")

    async def stop_listener(self) -> None:
        """Tinglovchini to'xtatadi."""
        if self._listener is None:
            return
        self._listener.cancel()
        # Chegara: tinglovchi Redis javobini kutib qolsa, to'xtatish osilib qolmasligi kerak.
        # shortcut: 5s bound on listener shutdown, upgrade when redis pubsub cancel is verified safe
        try:
            async with asyncio.timeout(5):
                await self._listener
        except (asyncio.CancelledError, TimeoutError):
            pass
        finally:
            self._listener = None

    async def _listen(self) -> None:  # pragma: no cover — uzluksiz sikl
        assert self._redis is not None
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(INVALIDATION_CHANNEL)
        try:
            async for message in pubsub.listen():
                if message.get("type") == "message":
                    self._loaded_at = 0.0
                    self._overrides = {}
                    logger.debug("settings_cache_cleared_by_signal")
        except RedisConnectionError:
            # To'xtatish paytida Redis ulanishni yopadi. Bu xato emas, lekin
            # tutilmasa har restartda traceback yozilardi — ya'ni haqiqiy
            # muammoni qidiradigan joyni ifloslantirardi.
            logger.debug("settings_listener_redis_closed")
        finally:
            # Ulanish allaqachon o'lgan bo'lishi mumkin — tozalash yopilishni
            # to'xtatmasligi kerak.
            with suppress(Exception):
                async with asyncio.timeout(2):
                    await pubsub.unsubscribe(INVALIDATION_CHANNEL)
            with suppress(Exception):
                async with asyncio.timeout(2):
                    await pubsub.aclose()  # type: ignore[no-untyped-call]  # shortcut: redis 5.3 PubSub.aclose is unannotated; remove when redis is typed

    # ------------------------------------------------------------------ meta

    @staticmethod
    def registry() -> Mapping[str, SettingSpec]:
        """Reyestrga to'g'ridan-to'g'ri kirish (admin UI uchun)."""
        return REGISTRY
