"""arq worker — uzoq yuklashlarni bot jarayonidan tashqarida bajaradi.

Ishga tushirish:

    arq app.worker.WorkerSettings

Nima uchun alohida jarayon (ADR-005, ADR-016):

* yt-dlp va ffmpeg protsessorni uzoq band qiladi; bot jarayonida bajarilsa
  boshqa foydalanuvchilarga javob kechikadi;
* navbat Redis'da saqlanadi, shuning uchun bot qayta ishga tushsa ham
  vazifalar yo'qolmaydi;
* worker'ni alohida mashinada ko'paytirib, gorizontal kengaytirish mumkin.
"""

from __future__ import annotations

from typing import Any, ClassVar

import structlog
from aiogram import Bot
from arq import cron
from arq.connections import RedisSettings

from app.infrastructure.container import QUEUE_NAME, Container, build_container
from app.infrastructure.observability.errors import init_error_reporting
from app.infrastructure.observability.monitoring import Monitoring
from app.main import make_bot
from app.modules.download.infrastructure.url_parser import ParsedUrl
from app.shared.config.settings import BootstrapSettings, get_settings
from app.shared.core.errors import TezSaverError

logger = structlog.get_logger(__name__)


def _bind_job(ctx: dict[str, Any], job: str) -> None:
    """Arq vazifasi kontekstini bog'laydi (faqat job_id va nomi, 0008.76)."""
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(job_id=ctx.get("job_id"), job=job)


async def broadcast_task(ctx: dict[str, Any], *, campaign_id: int) -> str:
    """Kampaniya tarqatish vazifasi (fon navbat)."""
    _bind_job(ctx, "broadcast_task")
    container: Container = ctx["container"]
    bot: Bot = ctx["bot"]
    result = await container.broadcast.run_campaign(bot, campaign_id)
    return f"sent:{result.sent}/{result.total}"


async def broadcast_sweep(ctx: dict[str, Any]) -> str:
    """Rejalashtirilgan, takroriy, API va trigger kampaniyalarni tekshiradi."""
    from app.modules.broadcast.infrastructure.pipeline.triggers import (
        process_api_queue,
        process_recurring,
        process_scheduled,
        process_triggers,
    )

    _bind_job(ctx, "broadcast_sweep")
    container: Container = ctx["container"]
    bot: Bot = ctx["bot"]
    engine = container.broadcast._engine
    campaigns = container.broadcast.campaigns

    scheduled = await process_scheduled(engine, bot, campaigns)
    recurring = await process_recurring(engine, bot, campaigns)
    api = await process_api_queue(engine, bot, campaigns, container.redis)
    triggers = await process_triggers(container.session_factory, engine, bot, campaigns)
    return f"scheduled={scheduled} recurring={recurring} api={api} triggers={triggers}"


async def download_task(
    ctx: dict[str, Any],
    *,
    user_db_id: int,
    tg_id: int,
    chat_id: int,
    notice_message_id: int,
    platform: str,
    media_id: str,
    canonical_url: str,
    original_url: str,
    quality: str,
    is_pro: bool,
    language: str,
) -> str:
    """Bitta yuklash vazifasi.

    Natija foydalanuvchiga to'g'ridan-to'g'ri yuboriladi va kutish xabari
    o'chiriladi.

    Returns:
        Qisqa holat satri (`arq` uni jurnalga yozadi).
    """
    _bind_job(ctx, "download_task")
    container: Container = ctx["container"]
    bot: Bot = ctx["bot"]

    parsed = ParsedUrl(
        platform=platform,
        media_id=media_id,
        canonical_url=canonical_url,
        original_url=original_url,
    )
    translator = container.translator
    t = await translator.for_user(user_language=language)

    try:
        batch = await container.downloads.execute(
            user_db_id=user_db_id,
            tg_id=tg_id,
            parsed=parsed,
            quality=quality,
            is_pro=is_pro,
        )
    except TezSaverError as exc:
        await _edit(bot, chat_id, notice_message_id, t(exc.message_key, **exc.context))
        return f"failed:{exc.message_key}"
    except Exception:
        logger.exception("worker_unexpected_error", canonical_url=canonical_url)
        await _edit(bot, chat_id, notice_message_id, t("error.unknown"))
        return "failed:unknown"

    from app.modules.download.presentation.handlers import send_batch

    await send_batch(
        bot=bot,
        chat_id=chat_id,
        notice_message_id=notice_message_id,
        container=container,
        t=t,
        batch=batch,
        parsed=parsed,
        quality=quality,
    )
    return "cached" if batch.from_cache else "downloaded"


async def _edit(bot: Bot, chat_id: int, message_id: int, text: str) -> None:
    """Kutish xabarini yangilaydi; imkonsiz bo'lsa yangi xabar yuboradi."""
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    except Exception:
        try:
            await bot.send_message(chat_id=chat_id, text=text)
        except Exception as exc:  # pragma: no cover — foydalanuvchi botni bloklagan
            logger.warning("user_notice_failed", chat_id=chat_id, error=str(exc))


async def startup(ctx: dict[str, Any]) -> None:
    """Worker ishga tushganda xizmatlarni quradi."""
    bootstrap: BootstrapSettings = get_settings()
    init_error_reporting(bootstrap.SENTRY_DSN, bootstrap.APP_ENV)
    bot = make_bot(bootstrap)
    container = build_container(bootstrap, bot)
    await container.settings.start_listener()

    ctx["bootstrap"] = bootstrap
    ctx["bot"] = bot
    ctx["container"] = container
    monitoring = Monitoring(
        bot=bot,
        engine=container.engine,
        redis=container.redis,
        ping_key=bootstrap.HC_PING_KEY,
        slug="tezsaver-worker",
        port=bootstrap.WORKER_PROBE_PORT,
    )
    try:
        await monitoring.start()
    except BaseException:
        await container.aclose()
        await bot.session.close()
        raise
    ctx["monitoring"] = monitoring
    await container.extractor.sweep_temp_files()
    logger.info("worker_starting", app_env=bootstrap.APP_ENV)


async def shutdown(ctx: dict[str, Any]) -> None:
    """Worker to'xtaganda ulanishlarni yopadi."""
    monitoring: Monitoring | None = ctx.get("monitoring")
    if monitoring is not None:
        await monitoring.stop()
    container: Container | None = ctx.get("container")
    bot: Bot | None = ctx.get("bot")
    if container is not None:
        await container.aclose()
    if bot is not None:
        await bot.session.close()
    logger.info("worker_stopped")


class _LazyRedisSettings:
    """`redis_settings` ni faqat murojaat qilinganda hisoblaydi.

    Modul darajasida hisoblansa, `app.worker` ni import qilish uchun `.env`
    kerak bo'lardi — bu testlarni va statik tahlilni imkonsiz qiladi.
    """

    def __get__(self, instance: object, owner: type | None = None) -> RedisSettings:
        return RedisSettings.from_dsn(get_settings().REDIS_URL)


class WorkerSettings:
    """arq uchun konfiguratsiya."""

    functions: ClassVar[list[Any]] = [download_task, broadcast_task]
    cron_jobs: ClassVar[list[Any]] = [cron(broadcast_sweep, minute=set(range(0, 60, 5)))]
    redis_settings = _LazyRedisSettings()
    on_startup = startup
    on_shutdown = shutdown
    queue_name = QUEUE_NAME
    #: Bir vaqtda bajariladigan vazifalar soni. Har biri yt-dlp va ffmpeg
    #: ishga tushirishi mumkin, shuning uchun ehtiyotkor qiymat.
    max_jobs = 4
    #: Vazifa muddati — `limits.job_timeout_seconds` dan uzunroq, shunda
    #: xizmat o'z xatoligini o'zi qaytara oladi.
    job_timeout = 900
    keep_result = 3600
