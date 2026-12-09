"""Muntazam tozalash ishlari.

Ishga tushirish:

    python -m app.maintenance

systemd timer orqali kuniga bir marta chaqiriladi (`deploy/`). Bot
jarayonining ichida emas: ikkalasi ham bazani tozalaydi, ya'ni ular
polling bilan bir vaqtda ishlashi shart emas, va alohida jarayon
yiqilsa bot ta'sirlanmaydi.

2026-09-10 da qo'shildi. Ikkala tozalash ham allaqachon yozilgan edi,
lekin ularni HECH KIM chaqirmasdi:

* `purge_old_receipts` — chop etilgan maxfiylik siyosati "P2P to'lov
  cheklari admin sozlamasidagi muddatdan keyin o'chiriladi" deb va'da
  beradi. Chaqiruvchisiz bu va'da bajarilmasdi.
* `purge_expired` — `cache.ttl_days` sozlamasi bor, lekin muddati
  o'tgan yozuvlarni hech narsa o'chirmasdi.
* `purge_old_deliveries` — 2026-09-10 miqyos o'lchovida qo'shildi: har
  kampaniya har qabul qiluvchi uchun qator yozadi (10M auditoriyada
  1.5 GB) va hech narsa uni o'chirmasdi.

Bundan tashqari admin paneli raqamlari shu yerda oldindan hisoblanadi
(`OverviewService.refresh`): jonli hisoblash 30M yuklashda 133 soniya
oladi, ya'ni panel Telegram javob kutish muddatiga sig'masdi.
"""

from __future__ import annotations

import asyncio
import sys

import structlog

from app.modules.admin.infrastructure.overview_service import OverviewService
from app.modules.broadcast.infrastructure.pipeline.campaign import BroadcastCampaignService
from app.modules.download.infrastructure.cache_service import CacheService
from app.modules.download.infrastructure.extractor import Extractor
from app.modules.payments.infrastructure.payment_service import PaymentService
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.service import UserService
from app.shared.config.settings import ConfigurationError, get_settings
from app.shared.core.db import make_engine, make_session_factory

logger = structlog.get_logger(__name__)


async def run() -> None:
    """Barcha tozalash ishlarini ketma-ket bajaradi.

    Konteyner qurilmaydi: u `Bot` talab qiladi, tozalashga esa faqat
    baza kerak. Telegram'ga chiqmaslik bu skriptni tarmoqdan ham
    mustaqil qiladi.
    """
    bootstrap = get_settings()
    engine = make_engine(
        bootstrap.DB_URL,
        pool_size=bootstrap.DB_POOL_SIZE,
        max_overflow=bootstrap.DB_MAX_OVERFLOW,
    )
    try:
        session_factory = make_session_factory(engine)
        settings = SettingsService(session_factory)

        payments = PaymentService(session_factory, settings, UserService(session_factory, settings))
        receipts = await payments.purge_old_receipts()
        logger.info("receipt_images_purged", receipts=receipts)

        cache = CacheService(session_factory, settings)
        cached = await cache.purge_expired()
        logger.info("expired_cache_purged", entries=cached)

        campaigns = BroadcastCampaignService(session_factory, settings)
        deliveries = await campaigns.purge_old_deliveries()
        logger.info("old_deliveries_purged", deliveries=deliveries)

        # Yarim qolgan yuklash fayllari. `Extractor.sweep_temp_files()` bot
        # ishga tushganda ham chaqiriladi, lekin u faqat crash'dan keyingi
        # holatni qoplaydi: yuklash `limits.job_timeout_seconds` bilan
        # uzilsa yoki Telegram'ga yuborish yiqilsa, fayl qoladi va bot
        # ishlashda davom etadi — restart bo'lmaguncha hech kim uni
        # o'chirmasdi.
        swept = await Extractor(settings, bootstrap.download_dir).sweep_temp_files()
        logger.info("temp_files_swept", swept=swept)

        # Tozalashdan KEYIN: raqamlar allaqachon o'chirilgan qatorlarni
        # sanamasin.
        overview = await OverviewService(session_factory, settings).refresh()
        logger.info(
            "panel_numbers_refreshed",
            users_total=overview.users_total,
            downloads_total=overview.downloads_total,
        )
    finally:
        await engine.dispose()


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
