"""Navbatga vazifa qo'yish.

Bot va worker bir xil Redis va bir xil navbat nomini ishlatadi. Navbat
o'chirilgan bo'lsa (`service.use_worker = false`), yuklash bot jarayonida
bajariladi — worker ishga tushirilmagan o'rnatishlar uchun shu kerak.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import structlog
from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.modules.settings.infrastructure.service import SettingsService

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Enqueued:
    """Navbatga qo'yilgan vazifa."""

    job_id: str


class QueueService:
    """arq navbatiga vazifa qo'yadi."""

    def __init__(self, redis_url: str, settings: SettingsService, queue_name: str) -> None:
        self._redis_url = redis_url
        self._settings = settings
        self._queue_name = queue_name
        self._pool: ArqRedis | None = None

    async def enabled(self) -> bool:
        """Navbat yoqilganmi?"""
        return await self._settings.get_bool("service.use_worker")

    async def enqueue(self, function: str, /, **kwargs: Any) -> Enqueued | None:
        """Vazifani navbatga qo'yadi.

        Returns:
            Navbatga qo'yilgan bo'lsa `Enqueued`, aks holda `None` — chaqiruvchi
            u holda vazifani o'zi bajaradi.
        """
        if not await self.enabled():
            return None

        pool = await self._ensure_pool()
        job = await pool.enqueue_job(function, _queue_name=self._queue_name, **kwargs)
        if job is None:  # pragma: no cover — bir xil job_id takrorlansa
            logger.warning("job_enqueue_failed", function=function)
            return None
        return Enqueued(job_id=job.job_id)

    async def _ensure_pool(self) -> ArqRedis:
        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(self._redis_url))
        return self._pool

    async def aclose(self) -> None:
        """Ulanishni yopadi."""
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None
