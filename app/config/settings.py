# app/config/settings.py
import json
import logging
from pathlib import Path
import sys
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import Field, SecretStr, field_validator, model_validator, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from loguru import logger
from rich.logging import RichHandler

# Loyiha asosiy papkasi
# INFO-101: Loyiha katalogini aniqlash.
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """
    TezSaver_Bot loyihasining barcha sozlamalarini boshqarish uchun model.
    Barcha maxfiy ma'lumotlar .env faylidan olinadi.
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra='ignore',
        validate_default=True,
        populate_by_name=True
    )

    # --- Asosiy bot sozlamalari ---
    # NEW-101: Bot uchun maxfiy token. SecretStr ma'lumotni loglarda yashiradi.
    BOT_TOKEN: SecretStr = Field(..., description="Telegram bot tokeni (BotFather'dan olinadi).")
    # NEW-102: Botning ishlash muhiti
    APP_ENV: Literal["development", "production", "staging"] = Field("development", description="Ilova ishlash muhiti.")
    # UPD-101: Admin ID'lar ro'yxatini to'g'ri o'qish uchun validatsiya qo'shildi.
    ADMIN_IDS: List[int] = Field(default_factory=list, description="Adminlarning Telegram ID'lari ro'yxati.")
    BOT_USERNAME: str = Field("TezSaver_Bot", description="Botning @username'i.")

    # --- Ma'lumotlar bazasi sozlamalari (MySQL) ---
    DATABASE_TYPE: Literal["mysql"] = Field("mysql", description="Foydalaniladigan ma'lumotlar bazasi turi.")
    # NEW-103: MySQLga asinxron ulanish uchun URL formati
    DB_URL: str = Field("mysql+aiomysql://root:password@localhost:3306/tezsaver_db", description="Ma'lumotlar bazasiga ulanish URL'i.")

    # UPD-102: Ulanish havzasi (Connection Pool) sozlamalari
    DB_POOL_SIZE: int = Field(10, ge=1, description="Ulanish havzasining maksimal hajmi.")
    DB_MAX_OVERFLOW: int = Field(5, ge=0, description="Ulanish havzasidagi maksimal qo'shimcha ulanishlar soni.")
    DB_ECHO: bool = Field(False, description="Konsolga SQL so'rovlarini aks ettirish.")

    # --- Kesh va media sozlamalari ---
    CACHE_DIR: Path = Field(BASE_DIR / "cache", description="Vaqtinchalik fayllar saqlanadigan papka.")
    MEDIA_DOWNLOAD_DIR: Path = Field(BASE_DIR / "data" / "downloads", description="Yuklab olingan media fayllar saqlanadigan papka.")
    MAX_FILE_SIZE_MB: int = Field(50, ge=1, description="Yuklab olinadigan faylning maksimal hajmi (MB).")

    # --- Log sozlamalari (Loguru va Rich) ---
    # NEW-104: Log darajasini dinamik boshqarish
    LOG_LEVEL: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"] = Field("INFO", description="Log darajasi.")
    LOG_FILE_PATH: Path = Field(BASE_DIR / "logs" / "bot.log", description="Log fayli yo'li.")

    # --- Media yuklash sozlamalari (yt-dlp va ffmpeg) ---
    # NEW-105: yt-dlp uchun qo'shimcha sozlamalar
    YTDLP_OPTIONS: Dict[str, Any] = Field(
        {
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "outtmpl": f"{MEDIA_DOWNLOAD_DIR}/%(id)s.%(ext)s",
            "noplaylist": True,
            "verbose": True,
            "force_keyframes_at_cuts": True,
            "postprocessors": [
                # FAQAT video bo'lganda audioni birlashtirish
                {"key": "FFmpegVideoRemuxer", "preferredcodec": "mp4"},
                # Audioni ajratib olish uchun
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
            ]
        },
        description="yt-dlp uchun sozlamalar lug'ati."
    )
    # NEW-106: FFmpeg uchun sozlamalar (asosan Path)
    FFMPEG_BINARY_PATH: Optional[str] = Field(None, description="FFmpeg ijro etiladigan faylning to'liq yo'li.")
    
    # --- Pro Account va to'lov sozlamalari ---
    # NEW-107: PRO obuna narxi va davri
    PRO_ACCOUNT_PRICE: float = Field(2.99, ge=0, description="PRO obunaning oylik narxi (USD).")
    PRO_ACCOUNT_MONTHS: int = Field(1, ge=1, description="PRO obuna davri (oylarda).")

    # NEW-108: To'lov tizimlari uchun kalitlar
    CLICK_SECRET_KEY: Optional[SecretStr] = Field(None, description="Click to'lov tizimi uchun maxfiy kalit.")
    PAYME_SECRET_KEY: Optional[SecretStr] = Field(None, description="Payme to'lov tizimi uchun maxfiy kalit.")
    
    # --- Validatsiya (Tekshirish) qoidalari ---
    @field_validator('ADMIN_IDS', mode='before')
    @classmethod
    def _parse_admin_ids_from_json(cls, v: Union[str, List[int]]) -> List[int]:
        """JSON formatidagi satrni admin ID'lar ro'yxatiga aylantirish."""
        if isinstance(v, str):
            try:
                parsed_list = json.loads(v)
                if not isinstance(parsed_list, list):
                    raise ValueError("JSON satri ro'yxat bo'lishi kerak.")
                return parsed_list
            except json.JSONDecodeError as e:
                raise ValueError(f"JSON formati noto'g'ri: {e}")
        return v
    
    @model_validator(mode='after')
    def check_directories_exist(self) -> 'Settings':
        """Kesh va media papkalari mavjudligini tekshirish, aks holda yaratish."""
        self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.MEDIA_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        # NEW-109: Log fayli papkasini yaratish
        self.LOG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        return self

# NEW-110: Sozlamalarni yuklash va loglashni sozlash
def setup_logging(log_level: str, log_file: Path) -> None:
    """Loguru va Rich yordamida loglashni sozlaydi."""
    logger.remove()  # Oldingi handlerlarni o'chirish
    logger.add(
        sys.stderr,
        level=log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        backtrace=True,
        diagnose=True,
        colorize=True,
    )
    logger.add(
        log_file,
        level=log_level,
        rotation="10 MB",  # Fayl hajmi 10MB ga yetganda yangi fayl yaratish
        compression="zip",
        enqueue=True,
        retention="1 month",
        encoding="utf-8"
    )
    # RichHandler ni qo'shish
    logger.add(RichHandler(rich_tracebacks=True), level=log_level, format="{message}")


def get_settings() -> Settings:
    """Sozlamalarni yuklash, validatsiya qilish va loglashni sozlash uchun yordamchi funksiya."""
    try:
        settings = Settings()  # type: ignore
        setup_logging(settings.LOG_LEVEL, settings.LOG_FILE_PATH)
        logger.info("Bot sozlamalari muvaffaqiyatli yuklandi va validatsiyadan o'tdi.")
        return settings
    except ValidationError as e:
        # UPD-103: Xatolik haqida batafsil ma'lumotni chiqarish
        print(f"Konfiguratsiya xatosi: {e}\nIltimos, sozlamalarni tekshirib, to'g'rilang.")
        exit(1)


# Loyiha bo'ylab ishlatish uchun Settings obyektini global e'lon qilish
settings = get_settings()

if __name__ == '__main__':
    # Test qilish uchun
    print(f"Bot tokeni: {settings.BOT_TOKEN.get_secret_value()[:5]}...")
    print(f"Admin ID'lari: {settings.ADMIN_IDS}")
    print(f"DB URL: {settings.DB_URL}")
    logger.info("Konfiguratsiya testi yakunlandi.")
