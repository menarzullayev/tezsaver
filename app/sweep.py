"""Kutayotgan reklama kampaniyalarini tekshiradi va ishga tushiradi.

Ishga tushirish:

    python -m app.sweep

systemd timer orqali har 5 daqiqada chaqiriladi (`deploy/`).

**Nega alohida jarayon.** Bu ish `app/worker.py` dagi `broadcast_sweep`
cron'ida ham bor, lekin worker `service.use_worker` bilan yoqiladi va u
sukut bo'yicha **o'chiq**. Natijada to'rtta funksiya jimgina ishlamasdi:

* rejalashtirilgan kampaniyalar — admin `⏰ Kampaniya #N rejalashtirildi`
  javobini olardi va kampaniya hech qachon ketmasdi;
* takroriy kampaniyalar;
* API navbati (`/reklama_api`);
* triggerlar (`broadcast_triggers`).

2026-09-10 da aniqlandi. Worker'ni yoqish ham yechim edi, lekin u
yuklashlarni ham navbatga ko'chiradi — ya'ni asosiy oqimga tegadi.
Taymer esa faqat shu ishni bajaradi va boshqa hech narsani o'zgartirmaydi.

Ikkinchi nusxa xavfi yo'q: `Type=oneshot` xizmatini systemd oldingisi
tugamaguncha qayta ishga tushirmaydi.
"""

from __future__ import annotations

import asyncio
import sys

import structlog

from app.infrastructure.container import build_container
from app.main import make_bot
from app.modules.broadcast.infrastructure.pipeline.triggers import (
    process_api_queue,
    process_recurring,
    process_scheduled,
    process_triggers,
)
from app.shared.config.settings import ConfigurationError, get_settings

logger = structlog.get_logger(__name__)


async def run() -> None:
    """To'rtta manbani ketma-ket tekshiradi."""
    bootstrap = get_settings()
    bot = make_bot(bootstrap)
    container = build_container(bootstrap, bot)
    try:
        # `_engine` xususiy, lekin `worker.py` ham aynan shu yo'ldan oladi:
        # `BroadcastService` uni tashqariga chiqarmaydi.
        engine = container.broadcast._engine
        campaigns = container.broadcast.campaigns

        scheduled = await process_scheduled(engine, bot, campaigns)
        recurring = await process_recurring(engine, bot, campaigns)
        api = await process_api_queue(engine, bot, campaigns, container.redis)
        triggers = await process_triggers(container.session_factory, engine, bot, campaigns)

        if scheduled or recurring or api or triggers:
            logger.info(
                "campaigns_started",
                scheduled=scheduled,
                recurring=recurring,
                api=api,
                triggers=triggers,
            )
    finally:
        await container.aclose()
        await bot.session.close()


def main() -> int:
    """CLI kirish nuqtasi."""
    try:
        asyncio.run(run())
    except ConfigurationError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
