"""Loglash: `structlog` hodisalari va standart `logging` yozuvlari bitta oqimga tushadi.

Har bir chaqiruv `logger.info("event_name", key=value)` ko'rinishida yoziladi. Kutubxonalar
(aiogram, yt-dlp) standart `logging` orqali yozadi — ular ham shu handlerlarga boradi,
aks holda ularning xatolari log fayliga umuman tushmas edi.
"""

from __future__ import annotations

import logging
import sys
import traceback
from pathlib import Path
from typing import Any, TextIO

import structlog

from app.shared.config.log_rotation import CompressingRotatingFileHandler

__all__ = ["configure_structlog", "level_number", "setup_logging"]

_MB = 1024 * 1024
_MONTH = 30 * 24 * 60 * 60
# `LOG_LEVEL` sozlamasida standart kutubxonada yo'q ikki daraja bor
_EXTRA_LEVELS = {"TRACE": 5, "SUCCESS": 25}


def level_number(name: str) -> int:
    """`LOG_LEVEL` nomini `logging` raqamiga o'giradi."""
    upper = name.upper()
    if upper in _EXTRA_LEVELS:
        return _EXTRA_LEVELS[upper]
    number = logging.getLevelName(upper)
    if not isinstance(number, int):
        raise ValueError(f"unknown log level: {name}")
    return number


def _shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.CallsiteParameterAdder(
            [
                structlog.processors.CallsiteParameter.FUNC_NAME,
                structlog.processors.CallsiteParameter.LINENO,
            ]
        ),
        structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S", utc=False),
        structlog.processors.StackInfoRenderer(),
    ]


def configure_structlog() -> None:
    """`structlog` yozuvlarini standart `logging` ga uzatadi."""
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *_shared_processors(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )


def _traceback_with_values(sio: TextIO, exc_info: Any) -> None:
    """Faqat `diagnose` yoqilganda: har bir ramkaning lokal qiymatlari bilan."""
    sio.write("\n" + "".join(traceback.TracebackException(*exc_info, capture_locals=True).format()))


def _formatter(*, colors: bool, diagnose: bool) -> logging.Formatter:
    renderer = structlog.dev.ConsoleRenderer(
        colors=colors,
        # standart formatter `rich` o'rnatilgan bo'lsa lokal qiymatlarni chiqaradi — tokenlar ham
        exception_formatter=_traceback_with_values if diagnose else structlog.dev.plain_traceback,
    )
    return structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_shared_processors(),
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, renderer],
    )


def setup_logging(log_level: str, log_file: Path, *, diagnose: bool = False) -> None:
    """Konsol va fayl loglarini sozlaydi.

    Bu funksiya idempotent: qayta chaqirilganda eski handlerlar yopilib olib
    tashlanadi, shuning uchun log darajasi ish vaqtida o'zgartirilganda
    xabarlar takrorlanmaydi.

    Args:
        log_level: Minimal log darajasi.
        log_file: Log fayli yo'li (10 MB dan keyin siqiladi, 30 kun saqlanadi).
        diagnose: `True` bo'lsa traceback ichida o'zgaruvchi qiymatlari
            ko'rsatiladi. Ishlab chiqarishda `False` bo'lishi shart — aks holda
            tokenlar va parollar log fayliga tushadi.
    """
    configure_structlog()
    number = level_number(log_level)

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(_formatter(colors=sys.stderr.isatty(), diagnose=diagnose))
    file_handler = CompressingRotatingFileHandler(
        log_file, max_bytes=10 * _MB, retention_seconds=_MONTH, compression="zip"
    )
    file_handler.setFormatter(_formatter(colors=False, diagnose=diagnose))

    # Daraja ildizga qo'yiladi: aks holda aiohttp va SQLAlchemy'ning DEBUG yozuvlari
    # har biri uchun `LogRecord` yaratilib, keyin tashlab yuborilardi.
    logging.basicConfig(handlers=[console, file_handler], level=number, force=True)


configure_structlog()
