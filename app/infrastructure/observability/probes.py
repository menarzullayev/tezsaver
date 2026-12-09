"""HTTP probe'lar faqat 127.0.0.1 da: /health (tirikmi), /ready (tayyormi), /metrics.

`/health` — konteyner va systemd tekshiruvi shu yo'lni ishlatadi: jarayon javob bersa 200.
`/ready` — tayyorlik: baza, Redis va (Telegram bilan ishlaydigan jarayonda) so'nggi getMe.
`/metrics` — Prometheus matn formati (prometheus-client), faqat tayyorlik o'lchovlari. Hech
qanday token, id yoki matn chiqmaydi. Har jarayon o'z registry'siga ega.
"""

from __future__ import annotations

from typing import Any

from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.infrastructure.observability.readiness import TelegramHealth, readiness

HOST = "127.0.0.1"


def make_app(
    *, engine: AsyncEngine, redis: Any, telegram: TelegramHealth | None
) -> web.Application:
    registry = CollectorRegistry()
    ready_gauge = Gauge("tezsaver_ready", "1 when every readiness check passes", registry=registry)
    db_gauge = Gauge("tezsaver_db_up", "1 when the database answers SELECT 1", registry=registry)
    redis_gauge = Gauge("tezsaver_redis_up", "1 when Redis answers PING", registry=registry)
    # Telegram o'lchovi faqat Telegram bilan ishlaydigan jarayonda: aks holda soxta 0 chiqardi.
    telegram_gauge = (
        Gauge(
            "tezsaver_telegram_up",
            "1 when the last getMe is recent (bot and worker only)",
            registry=registry,
        )
        if telegram is not None
        else None
    )
    app = web.Application()

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    async def ready(_request: web.Request) -> web.Response:
        state = await readiness(engine=engine, redis=redis, telegram=telegram)
        body = {
            "ready": state.ready,
            "db": state.db,
            "redis": state.redis,
            "telegram": state.telegram,
        }
        return web.json_response(body, status=200 if state.ready else 503)

    async def metrics(_request: web.Request) -> web.Response:
        state = await readiness(engine=engine, redis=redis, telegram=telegram)
        ready_gauge.set(int(state.ready))
        db_gauge.set(int(state.db))
        redis_gauge.set(int(state.redis))
        if telegram_gauge is not None and state.telegram is not None:
            telegram_gauge.set(int(state.telegram))
        return web.Response(
            body=generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST}
        )

    app.router.add_get("/health", health)
    app.router.add_get("/ready", ready)
    app.router.add_get("/metrics", metrics)
    return app


async def start_probes(app: web.Application, port: int) -> web.AppRunner:
    """Probe serverini 127.0.0.1:port da ishga tushiradi. Port band bo'lsa OSError ko'tariladi."""
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, HOST, port)
    try:
        await site.start()
    except OSError:
        await runner.cleanup()
        raise
    return runner
