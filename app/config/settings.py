"""Bootstrap sozlamalari.

Bu yerda **faqat** bazaga va Redis'ga yetib borish uchun kerak bo'lgan
qiymatlar qoladi. Ularni bazada saqlab bo'lmaydi — bazaga ulanish uchun
ularning o'zi kerak (tovuq va tuxum).

Qolgan **barcha** tunable qiymatlar `app.config.registry` da e'lon qilinadi
va admin tomonidan ish vaqtida, botni qayta ishga tushirmasdan o'zgartiriladi
(`app.services.settings_service`).

Modulni import qilish yon ta'sirsiz: qiymatlar faqat `get_settings()`
chaqirilganda o'qiladi.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from loguru import logger
from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.errors import ConfigurationError

BASE_DIR = Path(__file__).resolve().parent.parent.parent

__all__ = ["BASE_DIR", "BootstrapSettings", "ConfigurationError", "get_settings", "setup_logging"]


class BootstrapSettings(BaseSettings):
    """Ilova ishga tushishi uchun zarur minimal sozlamalar."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_default=True,
        populate_by_name=True,
    )

    # --- Bot ---
    BOT_TOKEN: SecretStr = Field(..., description="Telegram bot tokeni (BotFather'dan).")
    BOT_USERNAME: str = Field("TezSaver_Bot", description="Botning @username'i.")
    APP_ENV: Literal["development", "production", "staging"] = Field(
        "development", description="Ilova ishlash muhiti."
    )

    # Birinchi admin — usiz admin panelga kirib, qolgan sozlamalarni
    # (jumladan boshqa adminlarni) o'zgartirib bo'lmaydi.
    BOOTSTRAP_ADMIN_IDS: list[int] = Field(
        default_factory=list, description="Boshlang'ich adminlarning Telegram ID'lari."
    )

    # Lokal Bot API server (ADR-004) — 2 GB gacha fayl yuborish uchun.
    # Bo'sh bo'lsa Telegram'ning rasmiy serveri (50 MB chegara) ishlatiladi.
    BOT_API_URL: str | None = Field(
        None, description="Lokal telegram-bot-api manzili, masalan http://localhost:8081"
    )

    # --- Ma'lumotlar bazasi ---
    DB_URL: str = Field(
        "mysql+aiomysql://root:password@localhost:3306/tezsaver_db",
        description="Asinxron ulanish URL'i (bot va worker).",
    )
    DB_SYNC_URL: str = Field(
        "mysql+pymysql://root:password@localhost:3306/tezsaver_db",
        description="Alembic migratsiyalari uchun sinxron URL.",
    )
    DB_POOL_SIZE: int = Field(10, ge=1, description="Ulanish havzasining hajmi.")
    DB_MAX_OVERFLOW: int = Field(5, ge=0, description="Qo'shimcha ulanishlar soni.")
    DB_ECHO: bool = Field(False, description="SQL so'rovlarini konsolga chiqarish.")

    # --- Redis ---
    REDIS_URL: str = Field(
        "redis://localhost:6379/0",
        description="FSM, kesh, limitlar va navbat uchun Redis.",
    )

    # --- Fayl tizimi ---
    DATA_DIR: Path = Field(BASE_DIR / "data", description="Ish fayllari uchun asosiy papka.")
    LOG_FILE_PATH: Path = Field(BASE_DIR / "logs" / "bot.log", description="Log fayli.")
    LOG_LEVEL: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = Field(
        "INFO", description="Boshlang'ich log darajasi (keyin bazadan boshqariladi)."
    )

    # --- Yordamchi xossalar ---
    @property
    def is_production(self) -> bool:
        """Ishlab chiqarish muhitidami?"""
        return self.APP_ENV == "production"

    @property
    def download_dir(self) -> Path:
        """Vaqtinchalik yuklab olingan fayllar papkasi."""
        return self.DATA_DIR / "downloads"

    @property
    def cache_dir(self) -> Path:
        """Vaqtinchalik ish fayllari papkasi."""
        return self.DATA_DIR / "cache"

    @field_validator("BOOTSTRAP_ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v: str | list[int]) -> list[int]:
        """`[1,2]` (JSON) va `1,2` (vergul) formatlarini qo'llab-quvvatlaydi."""
        if not isinstance(v, str):
            return v

        raw = v.strip()
        if not raw:
            return []

        if raw.startswith(("[", "{")):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"BOOTSTRAP_ADMIN_IDS uchun JSON noto'g'ri: {exc}") from exc
            if not isinstance(parsed, list):
                raise ValueError(
                    "BOOTSTRAP_ADMIN_IDS ro'yxat bo'lishi kerak, masalan `[1,2]` yoki `1,2`."
                )
            return [int(item) for item in parsed]

        try:
            return [int(part.strip()) for part in raw.split(",") if part.strip()]
        except ValueError as exc:
            raise ValueError(
                f"BOOTSTRAP_ADMIN_IDS faqat butun sonlardan iborat bo'lishi kerak: {exc}"
            ) from exc

    @model_validator(mode="after")
    def _prepare_directories(self) -> BootstrapSettings:
        """Kerakli papkalarni yaratadi."""
        for directory in (self.download_dir, self.cache_dir, self.LOG_FILE_PATH.parent):
            directory.mkdir(parents=True, exist_ok=True)
        return self


def setup_logging(log_level: str, log_file: Path, *, diagnose: bool = False) -> None:
    """Loguru yordamida konsol va fayl loglarini sozlaydi.

    Bu funksiya idempotent: qayta chaqirilganda eski handlerlar olib
    tashlanadi, shuning uchun log darajasi ish vaqtida o'zgartirilganda
    xabarlar takrorlanmaydi.

    Args:
        log_level: Minimal log darajasi.
        log_file: Log fayli yo'li (rotatsiya bilan).
        diagnose: `True` bo'lsa traceback ichida o'zgaruvchi qiymatlari
            ko'rsatiladi. Ishlab chiqarishda `False` bo'lishi shart — aks holda
            tokenlar va parollar log fayliga tushadi.
    """
    logger.remove()
    logger.add(
        sys.stderr,
        level=log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        backtrace=True,
        diagnose=diagnose,
        colorize=True,
    )
    logger.add(
        log_file,
        level=log_level,
        rotation="10 MB",
        compression="zip",
        enqueue=True,
        retention="1 month",
        encoding="utf-8",
        backtrace=True,
        diagnose=diagnose,
    )


@lru_cache(maxsize=1)
def get_settings() -> BootstrapSettings:
    """Bootstrap sozlamalarini o'qiydi va loglashni sozlaydi.

    Raises:
        ConfigurationError: `.env` to'liq emas yoki qiymatlar noto'g'ri.
    """
    try:
        settings = BootstrapSettings()
    except ValidationError as exc:
        raise ConfigurationError(
            f"Konfiguratsiya xatosi:\n{exc}\n"
            "Iltimos, `.env` faylini `.env.example` asosida to'ldiring."
        ) from exc

    setup_logging(
        settings.LOG_LEVEL,
        settings.LOG_FILE_PATH,
        diagnose=not settings.is_production,
    )
    logger.info("Bootstrap sozlamalari yuklandi (muhit: {})", settings.APP_ENV)
    return settings


def __getattr__(name: str) -> Any:
    """`from app.config.settings import settings` uchun dangasa yuklash."""
    if name == "settings":
        return get_settings()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
