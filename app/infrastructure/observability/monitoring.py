"""Jarayon monitoringi: heartbeat (Healthchecks), tayyorlik va probe server bitta joyda.

Bot va worker ikkalasi ham shu sinfni ishlatadi: getMe pulse, daqiqalik tayyorlik tekshiruvi
va 127.0.0.1 probe server (/health, /ready, /metrics).
"""

from __future__ import annotations

from typing import Any

import structlog
from aiogram import Bot
from aiohttp import web

from app.infrastructure.observability.heartbeat import start_heartbeat, stop_heartbeat
from app.infrastructure.observability.probes import make_app, start_probes
from app.infrastructure.observability.readiness import TelegramHealth, readiness

logger = structlog.get_logger(__name__)


class Monitoring:
    def __init__(
        self,
        *,
        bot: Bot,
        engine: Any,
        redis: Any,
        ping_key: str,
        slug: str,
        port: int,
    ) -> None:
        self._bot = bot
        self._engine = engine
        self._redis = redis
        self._ping_key = ping_key
        self._slug = slug
        self._port = port
        self.telegram = TelegramHealth()
        self._heartbeat: Any = None
        self._runner: web.AppRunner | None = None

    async def _pulse(self) -> None:
        await self._bot.get_me()
        self.telegram.mark()

    async def _is_ready(self) -> bool:
        state = await readiness(engine=self._engine, redis=self._redis, telegram=self.telegram)
        return state.ready

    async def start(self) -> None:
        self._heartbeat = start_heartbeat(
            self._ping_key, self._slug, is_ready=self._is_ready, pulse=self._pulse
        )
        app = make_app(engine=self._engine, redis=self._redis, telegram=self.telegram)
        try:
            self._runner = await start_probes(app, self._port)
        except OSError as error:
            # Band port botni to'xtatmasin: heartbeat ishlayveradi, xato Sentry'ga boradi.
            logger.error("probe_server_failed", port=self._port, error_type=type(error).__name__)

    async def stop(self) -> None:
        await stop_heartbeat(self._heartbeat)
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
