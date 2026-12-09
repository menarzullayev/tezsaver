"""Xizmatlar konteyneri.

Barcha xizmatlar bir joyda quriladi va handler'larga middleware orqali
uzatiladi. Bu global holatdan qochish imkonini beradi: testlarda xuddi shu
konteyner boshqa baza va Redis bilan quriladi.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

from aiogram import Bot
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.modules.admin.infrastructure.overview_service import OverviewService
from app.modules.broadcast.infrastructure.broadcast_service import BroadcastService
from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.download_service import DownloadService
from app.modules.download.infrastructure.extractor import Extractor
from app.modules.download.infrastructure.queue_service import QueueService
from app.modules.limits.infrastructure.service import LimitService
from app.modules.payments.infrastructure.paid_media_service import PaidMediaService
from app.modules.payments.infrastructure.payment_service import PaymentService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.sponsors.infrastructure.gate_service import GateService
from app.modules.sponsors.infrastructure.sponsor_service import SponsorService
from app.modules.sponsors.infrastructure.telegram_membership import BotMembershipChecker
from app.modules.users.infrastructure.service import UserService
from app.shared.config.settings import BootstrapSettings
from app.shared.core.db import make_engine, make_session_factory
from app.shared.core.redis import make_redis
from app.shared.i18n.translator import Translator

#: Navbat nomi. Bot va worker bir xil qiymatni ishlatishi shart.
QUEUE_NAME = "tezsaver:downloads"


@dataclass(slots=True)
class Container:
    """Ilovaning barcha xizmatlari."""

    bootstrap: BootstrapSettings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: Redis
    settings: SettingsService
    users: UserService
    limits: LimitService
    cache: CacheService
    gate: GateService
    extractor: Extractor
    downloads: DownloadService
    payments: PaymentService
    queue: QueueService
    sponsors: SponsorService
    overview: OverviewService
    paid_media: PaidMediaService
    broadcast: BroadcastService
    translator: Translator
    #: Navbatsiz ishlaydigan fon vazifalar (broadcast kampaniyasi). Shutdown'da bekor qilinadi.
    background: set[asyncio.Task[None]] = field(default_factory=set)

    async def cancel_background(self, grace_seconds: float = 10.0) -> None:
        """Fon vazifalarni bekor qiladi va chegaralangan vaqt ichida tugashini kutadi.

        Kampaniya uzoq davom etishi mumkin, shuning uchun kutish `grace_seconds` bilan cheklangan.
        """
        tasks = list(self.background)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=grace_seconds)

    async def aclose(self) -> None:
        """Barcha ulanishlarni yopadi."""
        await self.cancel_background()
        await self.settings.stop_listener()
        await self.queue.aclose()
        await self.redis.aclose()
        await self.engine.dispose()


def build_container(
    bootstrap: BootstrapSettings,
    bot: Bot,
    *,
    engine: AsyncEngine | None = None,
    redis: Redis | None = None,
    download_dir: Path | None = None,
) -> Container:
    """Konteynerni quradi.

    `engine` va `redis` testlarda tayyor obyektlar bilan almashtiriladi.
    """
    db_engine = engine or make_engine(
        bootstrap.DB_URL,
        echo=bootstrap.DB_ECHO,
        pool_size=bootstrap.DB_POOL_SIZE,
        max_overflow=bootstrap.DB_MAX_OVERFLOW,
    )
    session_factory = make_session_factory(db_engine)
    redis_client = redis or make_redis(bootstrap.REDIS_URL)

    settings = SettingsService(session_factory, redis_client)
    users = UserService(session_factory, settings)
    limits = LimitService(redis_client, settings)
    cache = CacheService(session_factory, settings, redis_client)
    gate = GateService(session_factory, settings, redis_client, BotMembershipChecker(bot))
    extractor = Extractor(
        settings,
        download_dir or bootstrap.download_dir,
        local_api=bool(bootstrap.BOT_API_URL),
        redis=redis_client,
    )
    downloads = DownloadService(
        session_factory=session_factory,
        settings=settings,
        limits=limits,
        gate=gate,
        cache=cache,
        extractor=extractor,
    )

    return Container(
        bootstrap=bootstrap,
        engine=db_engine,
        session_factory=session_factory,
        redis=redis_client,
        settings=settings,
        users=users,
        limits=limits,
        cache=cache,
        gate=gate,
        extractor=extractor,
        downloads=downloads,
        payments=PaymentService(session_factory, settings, users),
        queue=QueueService(bootstrap.REDIS_URL, settings, QUEUE_NAME),
        sponsors=SponsorService(session_factory, settings),
        overview=OverviewService(session_factory, settings),
        paid_media=PaidMediaService(settings),
        broadcast=BroadcastService(session_factory, settings, redis_client, limits),
        translator=Translator(settings),
    )
