"""HTTP probe'lar faqat 127.0.0.1 da: /health (tirikmi), /ready (tayyormi), /metrics.

`/health` — konteyner va systemd tekshiruvi shu yo'lni ishlatadi: jarayon javob bersa 200.
`/ready` — tayyorlik: baza, Redis va (Telegram bilan ishlaydigan jarayonda) so'nggi getMe.
`/metrics` — Prometheus matn formati, faqat tayyorlik o'lchovlari. Hech qanday token, id yoki
matn chiqmaydi.
"""

from __future__ import annotations

from typing import Any

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncEngine

from app.infrastructure.observability.readiness import TelegramHealth, readiness

HOST = "127.0.0.1"


def make_app(
    *, engine: AsyncEngine, redis: Any, telegram: TelegramHealth | None
) -> web.Application:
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
        lines = [
            "# TYPE tezsaver_ready gauge",
            f"tezsaver_ready {int(state.ready)}",
            "# TYPE tezsaver_db_up gauge",
            f"tezsaver_db_up {int(state.db)}",
            "# TYPE tezsaver_redis_up gauge",
            f"tezsaver_redis_up {int(state.redis)}",
        ]
        if state.telegram is not None:
            lines += [
                "# TYPE tezsaver_telegram_up gauge",
                f"tezsaver_telegram_up {int(state.telegram)}",
            ]
        return web.Response(text="\n".join(lines) + "\n", content_type="text/plain")

    app.router.add_get("/health", health)
    app.router.add_get("/ready", ready)
    app.router.add_get("/metrics", metrics)
    return app


async def start_probes(app: web.Application, port: int) -> web.AppRunner:
    """Probe serverini 127.0.0.1:port da ishga tushiradi; runner'ni qaytaradi (to'xtatish uchun)."""
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, HOST, port)
    await site.start()
    return runner
