# app/config/settings.py
"""TezSaver_Bot konfiguratsiyasi.

Bu modulni import qilish yon ta'sirsiz (side-effect free). Sozlamalar faqat
`get_settings()` birinchi marta chaqirilganda o'qiladi va keshlanadi.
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

# INFO-101: Loyiha asosiy katalogini aniqlash (app/config/settings.py -> loyiha ildizi).
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class ConfigurationError(RuntimeError):
    """Sozlamalar noto'g'ri yoki to'liq emas."""


class Settings(BaseSettings):
    """TezSaver_Bot loyihasining barcha sozlamalari.

    Barcha maxfiy ma'lumotlar `.env` faylidan olinadi (namuna: `.env.example`).
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_default=True,
        populate_by_name=True,
    )

    # --- Asosiy bot sozlamalari ---
    # NEW-101: Bot uchun maxfiy token. SecretStr ma'lumotni loglarda yashiradi.
    BOT_TOKEN: SecretStr = Field(..., description="Telegram bot tokeni (BotFather'dan olinadi).")
    # NEW-102: Botning ishlash muhiti
    APP_ENV: Literal["development", "production", "staging"] = Field(
        "development", description="Ilova ishlash muhiti."
    )
    # UPD-101: Admin ID'lar ro'yxatini to'g'ri o'qish uchun validatsiya qo'shildi.
    ADMIN_IDS: list[int] = Field(
        default_factory=list, description="Adminlarning Telegram ID'lari ro'yxati."
    )
    BOT_USERNAME: str = Field("TezSaver_Bot", description="Botning @username'i.")

    # --- Ma'lumotlar bazasi sozlamalari (MySQL) ---
    DATABASE_TYPE: Literal["mysql"] = Field(
        "mysql", description="Foydalaniladigan ma'lumotlar bazasi turi."
    )
    # NEW-103: MySQLga asinxron ulanish uchun URL formati (bot uchun).
    DB_URL: str = Field(
        "mysql+aiomysql://root:password@localhost:3306/tezsaver_db",
        description="Ma'lumotlar bazasiga asinxron ulanish URL'i.",
    )
    # UPD-104: Alembic migratsiyalari sinxron drayverni talab qiladi (PyMySQL).
    DB_SYNC_URL: str = Field(
        "mysql+pymysql://root:password@localhost:3306/tezsaver_db",
        description="Alembic migratsiyalari uchun sinxron ulanish URL'i.",
    )

    # UPD-102: Ulanish havzasi (Connection Pool) sozlamalari
    DB_POOL_SIZE: int = Field(10, ge=1, description="Ulanish havzasining maksimal hajmi.")
    DB_MAX_OVERFLOW: int = Field(
        5, ge=0, description="Ulanish havzasidagi maksimal qo'shimcha ulanishlar soni."
    )
    DB_ECHO: bool = Field(False, description="Konsolga SQL so'rovlarini aks ettirish.")

    # --- Kesh va media sozlamalari ---
    CACHE_DIR: Path = Field(
        BASE_DIR / "cache", description="Vaqtinchalik fayllar saqlanadigan papka."
    )
    MEDIA_DOWNLOAD_DIR: Path = Field(
        BASE_DIR / "data" / "downloads",
        description="Yuklab olingan media fayllar saqlanadigan papka.",
    )
    MAX_FILE_SIZE_MB: int = Field(
        50, ge=1, description="Yuklab olinadigan faylning maksimal hajmi (MB)."
    )

    # --- Log sozlamalari (Loguru) ---
    # NEW-104: Log darajasini dinamik boshqarish
    LOG_LEVEL: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = Field(
        "INFO", description="Log darajasi."
    )
    LOG_FILE_PATH: Path = Field(BASE_DIR / "logs" / "bot.log", description="Log fayli yo'li.")

    # --- Media yuklash sozlamalari (yt-dlp va ffmpeg) ---
    # NEW-105: yt-dlp uchun asosiy (video) sozlamalar.
    # DIQQAT: `outtmpl` qiymati `MEDIA_DOWNLOAD_DIR` asosida validatsiyadan keyin
    # hisoblanadi (pastdagi `_prepare_runtime_state` ga qarang).
    # Audio-only rejim uchun chaqiruv joyida `postprocessors` ni
    # `FFmpegExtractAudio` bilan almashtiring — uni bu yerda saqlash har qanday
    # video yuklashda ovozni ajratib, videoni yo'q qiladi.
    YTDLP_OPTIONS: dict[str, Any] = Field(
        default_factory=lambda: {
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "postprocessors": [
                {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"},
            ],
        },
        description="yt-dlp uchun sozlamalar lug'ati.",
    )
    # NEW-106: FFmpeg uchun sozlamalar (asosan Path)
    FFMPEG_BINARY_PATH: str | None = Field(
        None, description="FFmpeg ijro etiladigan faylning to'liq yo'li."
    )

    # --- Pro Account va to'lov sozlamalari ---
    # NEW-107: PRO obuna narxi va davri
    PRO_ACCOUNT_PRICE: float = Field(2.99, ge=0, description="PRO obunaning oylik narxi (USD).")
    PRO_ACCOUNT_MONTHS: int = Field(1, ge=1, description="PRO obuna davri (oylarda).")

    # NEW-108: To'lov tizimlari uchun kalitlar
    CLICK_SECRET_KEY: SecretStr | None = Field(
        None, description="Click to'lov tizimi uchun maxfiy kalit."
    )
    PAYME_SECRET_KEY: SecretStr | None = Field(
        None, description="Payme to'lov tizimi uchun maxfiy kalit."
    )

    # --- Yordamchi xossalar ---
    @property
    def is_production(self) -> bool:
        """Ishlab chiqarish muhitida ishlayaptimi?"""
        return self.APP_ENV == "production"

    @property
    def max_file_size_bytes(self) -> int:
        """Maksimal fayl hajmi baytlarda."""
        return self.MAX_FILE_SIZE_MB * 1024 * 1024

    # --- Validatsiya (Tekshirish) qoidalari ---
    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v: str | list[int]) -> list[int]:
        """`[1,2]` (JSON) yoki `1,2` (vergul bilan) formatlarini ro'yxatga aylantirish."""
        if not isinstance(v, str):
            return v

        raw = v.strip()
        if not raw:
            return []

        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"ADMIN_IDS uchun JSON formati noto'g'ri: {exc}") from exc
            if not isinstance(parsed, list):
                raise ValueError("ADMIN_IDS JSON satri ro'yxat bo'lishi kerak.")
            return parsed

        # UPD-105: `ADMIN_IDS=123,456` ko'rinishini ham qo'llab-quvvatlash.
        return [int(part.strip()) for part in raw.split(",") if part.strip()]

    @model_validator(mode="after")
    def _prepare_runtime_state(self) -> Settings:
        """Kerakli papkalarni yaratish va yt-dlp `outtmpl` yo'lini hisoblash."""
        for directory in (self.CACHE_DIR, self.MEDIA_DOWNLOAD_DIR, self.LOG_FILE_PATH.parent):
            directory.mkdir(parents=True, exist_ok=True)

        # UPD-103: Ilgari `outtmpl` klass tanasida f-string orqali qurilgan va
        # `FieldInfo` obyektining `repr` ini yo'lga aylantirib yuborgan edi.
        self.YTDLP_OPTIONS["outtmpl"] = str(self.MEDIA_DOWNLOAD_DIR / "%(id)s.%(ext)s")

        if self.FFMPEG_BINARY_PATH:
            self.YTDLP_OPTIONS["ffmpeg_location"] = self.FFMPEG_BINARY_PATH

        return self


# NEW-110: Loglashni sozlash
def setup_logging(log_level: str, log_file: Path, *, diagnose: bool = False) -> None:
    """Loguru yordamida konsol va fayl loglarini sozlaydi.

    Args:
        log_level: Minimal log darajasi.
        log_file: Log fayli yo'li (rotatsiya bilan).
        diagnose: `True` bo'lsa traceback ichida o'zgaruvchi qiymatlari ko'rsatiladi.
            Ishlab chiqarishda `False` bo'lishi shart — aks holda tokenlar va
            parollar loglarga tushib qolishi mumkin.
    """
    logger.remove()  # Oldingi handlerlarni o'chirish (idempotent qayta sozlash)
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
        rotation="10 MB",  # Fayl hajmi 10MB ga yetganda yangi fayl yaratish
        compression="zip",
        enqueue=True,
        retention="1 month",
        encoding="utf-8",
        backtrace=True,
        diagnose=diagnose,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Sozlamalarni o'qiydi, validatsiya qiladi va loglashni sozlaydi.

    Natija keshlanadi, shuning uchun loglash faqat bir marta sozlanadi.

    Raises:
        ConfigurationError: `.env` fayli to'liq emas yoki qiymatlar noto'g'ri.
    """
    try:
        settings = Settings()
    except ValidationError as exc:
        # UPD-106: `exit()` o'rniga xatolik ko'tariladi — bu modulni test qilish va
        # import qilishni xavfsiz qiladi. Entrypoint uni ushlab, chiroyli chiqadi.
        raise ConfigurationError(
            f"Konfiguratsiya xatosi:\n{exc}\n"
            "Iltimos, `.env` faylini `.env.example` asosida to'ldiring."
        ) from exc

    setup_logging(
        settings.LOG_LEVEL,
        settings.LOG_FILE_PATH,
        diagnose=not settings.is_production,
    )
    logger.info("Bot sozlamalari muvaffaqiyatli yuklandi va validatsiyadan o'tdi.")
    return settings


def __getattr__(name: str) -> Any:
    """`from app.config.settings import settings` uchun dangasa (lazy) yuklash.

    Modulni import qilishning o'zi `.env` ni talab qilmaydi; sozlamalar faqat
    `settings` atributiga murojaat qilinganda o'qiladi.
    """
    if name == "settings":
        return get_settings()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
