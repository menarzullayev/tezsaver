"""Bot entrypoint.

Ishga tushirish:

    python -m app.main
"""

from __future__ import annotations

import asyncio
import contextlib
import sys

import structlog
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.infrastructure.container import Container, build_container
from app.infrastructure.observability.errors import init_error_reporting
from app.infrastructure.observability.monitoring import Monitoring
from app.modules.admin.infrastructure.bot_profile_service import BotProfileService
from app.modules.admin.presentation import handlers as admin
from app.modules.broadcast.presentation import handlers as broadcast
from app.modules.download.presentation import handlers as download
from app.modules.download.presentation import inline
from app.modules.payments.presentation import handlers as payments
from app.modules.sponsors.presentation import handlers as sponsors
from app.modules.users.presentation import common
from app.modules.users.presentation import handlers as user_settings
from app.presentation import errors
from app.presentation.context import ContextMiddleware, MaintenanceMiddleware
from app.presentation.logging_context import HandlerLogContext, UpdateLogContext
from app.shared.config.settings import BootstrapSettings, ConfigurationError, get_settings
from app.shared.core.db import create_all
from app.shared.middlewares.rich_emoji import RichEmojiMiddleware

logger = structlog.get_logger(__name__)


def make_bot(bootstrap: BootstrapSettings) -> Bot:
    """Botni quradi.

    `BOT_API_URL` berilgan bo'lsa lokal Bot API serveri ishlatiladi —
    bu 2 GB gacha fayl yuborish imkonini beradi (ADR-004).
    """
    session = None
    if bootstrap.BOT_API_URL:
        base = bootstrap.BOT_API_URL.rstrip("/")
        session = AiohttpSession(
            api=TelegramAPIServer(
                base=f"{base}/bot{{token}}/{{method}}",
                file=f"{base}/file/bot{{token}}/{{path}}",
            )
        )
    return Bot(
        token=bootstrap.BOT_TOKEN.get_secret_value(),
        session=session,
        default=DefaultBotProperties(parse_mode=None),
    )


def build_dispatcher(container: Container, *, storage: BaseStorage | None = None) -> Dispatcher:
    """Dispatcher'ni quradi va handler'larni ulaydi."""
    dispatcher = Dispatcher(storage=storage or RedisStorage(container.redis))

    context = ContextMiddleware(container)
    maintenance = MaintenanceMiddleware()
    # Kontekst har bir handler `container` oladigan yangilanish turiga
    # ulanishi shart. Texnik ishlar rejimi esa faqat foydalanuvchi bilan
    # muloqotga tegishli: kirish so'rovini tasdiqlamaslik homiyni jazolaydi,
    # to'lovni yozmaslik esa pulni yo'qotadi.
    for observer in (
        dispatcher.message,
        dispatcher.callback_query,
        dispatcher.chat_join_request,
        dispatcher.chat_member,
        dispatcher.my_chat_member,
        dispatcher.inline_query,
        dispatcher.purchased_paid_media,
    ):
        observer.middleware(context)
        observer.middleware(HandlerLogContext())
    for observer in (dispatcher.message, dispatcher.callback_query):
        observer.middleware(maintenance)
    dispatcher.update.outer_middleware(UpdateLogContext())

    # Xato routeri birinchi ulanadi: u `errors` kuzatuvchisiga yozadi va
    # oddiy yangilanishlar bilan raqobatlashmaydi.
    dispatcher.include_router(errors.build_router(container))
    # Admin birinchi: `/admin` boshqa handler'ga tushib ketmasligi kerak.
    dispatcher.include_router(admin.build_router())
    dispatcher.include_router(payments.build_router())
    dispatcher.include_router(sponsors.build_router())
    dispatcher.include_router(broadcast.build_router())
    dispatcher.include_router(common.build_router())
    dispatcher.include_router(user_settings.build_router())
    dispatcher.include_router(download.build_router())
    dispatcher.include_router(inline.build_router())
    return dispatcher


async def startup(bootstrap: BootstrapSettings, bot: Bot, container: Container) -> None:
    """Polling boshlanishidan oldingi butun tayyorgarlik.

    `run()` dan ajratilgan, chunki u `get_settings()` orqali haqiqiy `.env`
    ni o'qiydi va polling boshlaydi — ya'ni sinab bo'lmaydi. Bu yerdagi
    ketma-ketlik esa haqiqiy baza, Redis va Telegram serveri bilan to'liq
    tekshiriladi.
    """
    await create_all(container.engine)
    await container.settings.start_listener()
    # Sozlamalar tayyor bo'lgach ulanadi: middleware har chaqiruvda
    # `ui.rich_emoji` ni o'qiydi.
    bot.session.middleware(RichEmojiMiddleware(container.settings))
    # Oldingi ishlash paytida yarim qolgan fayllarni supuradi.
    await container.extractor.sweep_temp_files()

    dynamic = await container.settings.get_list("service.admin_ids")
    profile = BotProfileService(container.translator)
    await profile.sync_commands(
        bot,
        admin_ids=sorted({*bootstrap.BOOTSTRAP_ADMIN_IDS, *(int(i) for i in dynamic)}),
    )
    await profile.sync_profile(bot)
    await profile.sync_admin_rights(bot)


async def run() -> None:
    """Botni ishga tushiradi."""
    bootstrap = get_settings()
    init_error_reporting(bootstrap.SENTRY_DSN, bootstrap.APP_ENV)
    bot = make_bot(bootstrap)
    container = build_container(bootstrap, bot)

    await startup(bootstrap, bot, container)

    dispatcher = build_dispatcher(container)
    logger.info("app_starting", app_env=bootstrap.APP_ENV)
    monitoring = Monitoring(
        bot=bot,
        engine=container.engine,
        redis=container.redis,
        ping_key=bootstrap.HC_PING_KEY,
        slug="tezsaver-bot",
        port=bootstrap.PROBE_PORT,
    )
    try:
        await monitoring.start()
        await bot.delete_webhook(drop_pending_updates=False)
        await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())
    finally:
        await monitoring.stop()
        await container.aclose()
        await bot.session.close()
        logger.info("app_stopped")


def main() -> int:
    """CLI kirish nuqtasi."""
    try:
        asyncio.run(run())
    except ConfigurationError as exc:
        # Xabar o'zi to'liq ("Konfiguratsiya xatosi: ..."), prefiks qo'shilmaydi.
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:  # pragma: no cover — qo'lda to'xtatish
        return 0
    return 0


if __name__ == "__main__":  # pragma: no cover
    with contextlib.suppress(KeyboardInterrupt):
        raise SystemExit(main())
