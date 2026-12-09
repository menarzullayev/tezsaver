"""Loglash: `structlog` va standart `logging` yozuvlari bitta zanjirdan stdout'ga chiqadi.

Production'da loglar systemd journal orqali o'qiladi (`journalctl`), shuning uchun fayl
handler yo'q: stdout'ga bitta JSON obyekt har qatorda. `LOG_FORMAT=console` faqat
mahalliy ishlab chiqish uchun. Kutubxonalar (aiogram, yt-dlp) standart `logging` orqali
yozadi — ular ham shu zanjirdan o'tadi.

Maxfiy kalitlar (token, password, ...) va Telegram bot token'iga o'xshash matnlar
har bir qatorda maskalanadi. Traceback ichidagi lokal qiymatlar faqat `diagnose=True`
bo'lganda chiqadi, bu esa production'da settings tomonidan majburan o'chiriladi.
"""

from __future__ import annotations

import logging
import re
import sys
import traceback
from collections.abc import Mapping, MutableMapping
from typing import Any, Literal, TextIO

import structlog

__all__ = ["LOG_FORMATS", "configure_logging", "level_number", "mask"]

MASK = "***"
# Kalit nomi shu qismlardan birini o'z ichiga olsa, qiymat maskalanadi.
SECRET_KEY_PARTS = (
    "token",
    "password",
    "secret",
    "api_key",
    "authorization",
    "cookie",
    "phone",
    "init_data",
    "session_string",
    "dsn",
)
# Telegram bot token'i: raqamli bot id, ikki nuqta, 30+ belgi.
BOT_TOKEN_RE = re.compile(r"(?<!\d)\d{5,16}:[A-Za-z0-9_-]{30,}")
LOG_FORMATS = ("json", "console")
LogFormat = Literal["json", "console"]

# `LOG_LEVEL` sozlamasida standart kutubxonada yo'q ikki daraja bor.
_EXTRA_LEVELS = {"TRACE": 5, "SUCCESS": 25}
for _name, _number in _EXTRA_LEVELS.items():
    logging.addLevelName(_number, _name)


def level_number(name: str) -> int:
    """`LOG_LEVEL` nomini `logging` raqamiga o'giradi."""
    upper = name.upper()
    if upper in _EXTRA_LEVELS:
        return _EXTRA_LEVELS[upper]
    number = logging.getLevelName(upper)
    if not isinstance(number, int):
        raise ValueError(f"unknown log level: {name}")
    return number


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in SECRET_KEY_PARTS)


def mask(value: Any) -> Any:
    """`value` ichidagi maxfiy kalitlar va token'simon matnlarni maskalaydi (rekursiv)."""
    if isinstance(value, str):
        return BOT_TOKEN_RE.sub(MASK, value)
    if isinstance(value, Mapping):
        return {k: MASK if _is_secret_key(str(k)) else mask(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [mask(item) for item in value]
    return value


def _redact(_logger: Any, _method: str, event_dict: MutableMapping[str, Any]) -> Any:
    """structlog processor: yozuvning har bir maydonini, xabar ham kiradi, maskalaydi."""
    return {k: MASK if _is_secret_key(str(k)) else mask(v) for k, v in event_dict.items()}


def _shared_processors() -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
    ]


def _exception_text(diagnose: bool) -> Any:
    """`exc_info` ni matnga aylantiradi. `diagnose` bo'lsa lokal qiymatlar ham kiradi.

    Production'da `diagnose` har doim False: traceback'da tokenlar ko'rinmaydi (redaction
    faqat kalit nomi bo'yicha ishlaydi, lokal qiymatlar esa nomsiz).
    """

    def processor(_logger: Any, _method: str, event_dict: MutableMapping[str, Any]) -> Any:
        exc_info = event_dict.pop("exc_info", None)
        if exc_info is True:
            exc_info = sys.exc_info()
        # Istisno obyekti (`exc_info=event.exception`): standart logging ham shunday qabul qiladi.
        if isinstance(exc_info, BaseException):
            exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
        if isinstance(exc_info, tuple) and exc_info[0] is not None:
            tb = traceback.TracebackException(*exc_info, capture_locals=diagnose)
            event_dict["exception"] = "".join(tb.format()).rstrip()
        return event_dict

    return processor


def _formatter(log_format: LogFormat, *, diagnose: bool) -> logging.Formatter:
    renderer: Any = (
        structlog.processors.JSONRenderer(ensure_ascii=False)
        if log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    return structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=[*_shared_processors(), structlog.stdlib.ExtraAdder()],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            _exception_text(diagnose),
            _redact,
            renderer,
        ],
    )


def configure_logging(
    log_level: str = "INFO",
    *,
    log_format: LogFormat = "json",
    diagnose: bool = False,
    stream: TextIO | None = None,
) -> None:
    """Loglashni sozlaydi: bitta stdout handler, qayta chaqirilsa handlerlar takrorlanmaydi.

    Args:
        log_level: Minimal daraja (TRACE, DEBUG, INFO, SUCCESS, WARNING, ERROR, CRITICAL).
            Ish vaqtida o'zgartirilganda ham handler bitta qoladi.
        log_format: `json` (production, standart) yoki `console` (faqat mahalliy).
        diagnose: `True` bo'lsa traceback ichida lokal qiymatlar chiqadi. Production'da
            `False` bo'lishi shart: settings uni majburan o'chiradi.
        stream: Chiqish oqimi; sukut bo'yicha `sys.stdout`.
    """
    if log_format not in LOG_FORMATS:
        raise ValueError(f"LOG_FORMAT must be one of {LOG_FORMATS}, got {log_format!r}")
    number = level_number(log_level)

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
    if stream is None and hasattr(sys.stdout, "reconfigure"):
        # systemd ostida stdout kodlashi muhitga bog'liq: Kirill va emoji o'qilishi uchun UTF-8.
        sys.stdout.reconfigure(encoding="utf-8")
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(_formatter(log_format, diagnose=diagnose))
    root = logging.getLogger()
    # Daraja ildizga qo'yiladi: aiohttp va SQLAlchemy'ning DEBUG yozuvlari uchun
    # `LogRecord` yaratilib, keyin tashlab yuborilmasin.
    root.handlers[:] = [handler]
    root.setLevel(number)
