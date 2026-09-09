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

import inspect
import json
import logging
import sys
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from loguru import logger
from pydantic import (
    Field,
    PrivateAttr,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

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

    # Ishlab chiqarishda majburan o'chirilgan bayroqlar. Xususiy atribut —
    # aks holda pydantic-settings uni ham muhit o'zgaruvchisi deb izlardi.
    _unsafe_flags_disabled: tuple[str, ...] = PrivateAttr(default=())

    # --- Bot ---
    BOT_TOKEN: SecretStr = Field(..., description="Telegram bot tokeni (BotFather'dan).")
    BOT_USERNAME: str = Field("TezSaver_Bot", description="Botning @username'i.")
    APP_ENV: Literal["development", "production", "staging"] = Field(
        "development", description="Ilova ishlash muhiti."
    )

    # Birinchi admin — usiz admin panelga kirib, qolgan sozlamalarni
    # (jumladan boshqa adminlarni) o'zgartirib bo'lmaydi.
    #
    # `NoDecode` shart: usiz pydantic-settings muhit o'zgaruvchisini avval
    # JSON sifatida o'qishga urinadi va `123,456` ni JSONDecodeError bilan
    # rad etadi — quyidagi validatorga yetib ham bormaydi.
    BOOTSTRAP_ADMIN_IDS: Annotated[list[int], NoDecode] = Field(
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
    # Sukut bo'yicha o'chiq va muhitga bog'liq emas: yoqilganda loguru
    # traceback ichiga o'zgaruvchi qiymatlarini yozadi, ya'ni bot tokeni va
    # baza paroli log fayliga tushadi. Faqat sinov tokeni bilan ishlayotgan
    # dasturchi ataylab yoqishi uchun.
    LOG_DIAGNOSE: bool = Field(
        False, description="Traceback ichida o'zgaruvchi qiymatlarini ko'rsatish (maxfiy!)."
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

    @field_validator("BOT_TOKEN")
    @classmethod
    def _require_real_token(cls, v: SecretStr) -> SecretStr:
        """Bo'sh yoki shaklsiz tokenni ishga tushishdayoq rad etadi.

        Bo'sh token qabul qilinsa bot muammosiz ishga tushadi va faqat birinchi
        Telegram so'rovida tushunarsiz 401 bilan yiqiladi. Xatoni shu yerda,
        aniq nom bilan berish arzonroq.
        """
        raw = v.get_secret_value().strip()
        if not raw:
            raise ValueError("BOT_TOKEN bo'sh — BotFather'dan olingan tokenni kiriting.")
        if ":" not in raw:
            raise ValueError("BOT_TOKEN shakli noto'g'ri, `123456:ABC-DEF` ko'rinishida bo'ladi.")
        return v

    @field_validator("BOOTSTRAP_ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v: str | int | list[int]) -> list[int]:
        """`[1,2]` (JSON), `1,2` (vergul) va yagona `123` formatlarini qabul qiladi.

        pydantic-settings murakkab tipdagi muhit o'zgaruvchisini avval JSON
        sifatida o'qiydi. Shuning uchun `BOOTSTRAP_ADMIN_IDS=123` bu yerga
        satr emas, `int` bo'lib keladi — uni ro'yxatga o'rash kerak.
        """
        if isinstance(v, bool):
            raise ValueError("BOOTSTRAP_ADMIN_IDS mantiqiy qiymat bo'la olmaydi.")
        if isinstance(v, int):
            return [v]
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

    @model_validator(mode="after")
    def _disable_unsafe_flags_in_production(self) -> BootstrapSettings:
        """Ishlab chiqarishda xavfli nosozlik bayroqlarini o'chiradi.

        `LOG_DIAGNOSE` traceback ichidagi o'zgaruvchilarni — jumladan bot
        tokenini — log fayliga yozadi; `DB_ECHO` har bir SQL so'rovni
        parametrlari bilan chiqaradi. Ikkalasi ham `.env` da nosozlikni
        qidirgandan keyin tasodifan `true` bo'lib qolishi mumkin, shuning
        uchun bu yerda taqiq yozma kelishuv emas, majburiy qoida: production
        muhitida ular qiymatidan qat'i nazar o'chiriladi.

        Ishga tushirishni to'xtatmaymiz — noto'g'ri bayroq tufayli bot
        umuman ko'tarilmasligi undan ko'ra battar. Buning o'rniga
        `get_settings()` ogohlantirish yozadi.
        """
        if not self.is_production:
            return self

        disabled: list[str] = []
        if self.LOG_DIAGNOSE:
            self.LOG_DIAGNOSE = False
            disabled.append("LOG_DIAGNOSE")
        if self.DB_ECHO:
            self.DB_ECHO = False
            disabled.append("DB_ECHO")

        self._unsafe_flags_disabled = tuple(disabled)
        return self

    @property
    def unsafe_flags_disabled(self) -> tuple[str, ...]:
        """Production tufayli majburan o'chirilgan bayroqlar nomlari."""
        return self._unsafe_flags_disabled


class _InterceptHandler(logging.Handler):
    """Standart `logging` yozuvlarini loguru'ga uzatadi.

    Bularsiz aiogram va yt-dlp xatolari log fayliga umuman tushmaydi: ular
    standart `logging` orqali yozadi, loguru esa uni ko'rmaydi. 2026-09-09
    da o'lchangani — faylda 1 ta ERROR, o'sha davr uchun `journalctl` da 57
    ta xato satri. Ya'ni fayl sog'lom ko'rinar, aslida esa unday emas edi.

    Ayniqsa muhimi: handler ichidagi kutilmagan xatoni aiogram aynan shu
    yo'l bilan yozadi.
    """

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        # Ramka chuqurligini topamiz — aks holda har bir satr manbasi
        # `logging/__init__.py` bo'lib ko'rinadi.
        frame, depth = inspect.currentframe(), 0
        while frame and (depth == 0 or frame.f_code.co_filename == logging.__file__):
            frame = frame.f_back
            depth += 1
        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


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
    # Kutubxonalar standart `logging` ishlatadi — ularni ham shu oqimga olamiz.
    # Daraja o'sha yerda ham qo'yiladi: aks holda aiohttp va SQLAlchemy'ning
    # DEBUG yozuvlari har biri uchun `LogRecord` yaratilib, matni tuzilib,
    # keyin loguru tomonidan tashlab yuborilardi — bekorga sarflangan ish.
    logging.basicConfig(
        handlers=[_InterceptHandler()], level=logger.level(log_level).no, force=True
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
        # `str(exc)` har bir xatoga `input_value=...` ni qo'shadi — noto'g'ri
        # yozilgan BOT_TOKEN shu yo'l bilan konsolga va log fayliga tushardi.
        # Shuning uchun xabar faqat maydon nomi va sababdan quriladi.
        details = "\n".join(
            f"  {'.'.join(str(part) for part in err['loc']) or 'model'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ConfigurationError(
            f"Konfiguratsiya xatosi:\n{details}\n"
            "Iltimos, `.env` faylini `.env.example` asosida to'ldiring."
        ) from exc

    setup_logging(
        settings.LOG_LEVEL,
        settings.LOG_FILE_PATH,
        diagnose=settings.LOG_DIAGNOSE,
    )
    if settings.unsafe_flags_disabled:
        logger.warning(
            "Production muhiti: {} majburan o'chirildi — bu bayroqlar log va "
            "traceback ichiga maxfiy qiymatlarni chiqaradi.",
            ", ".join(settings.unsafe_flags_disabled),
        )
    logger.info("Bootstrap sozlamalari yuklandi (muhit: {})", settings.APP_ENV)
    return settings


def __getattr__(name: str) -> Any:
    """`from app.config.settings import settings` uchun dangasa yuklash."""
    if name == "settings":
        return get_settings()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
