"""`app.config.settings` uchun testlar.

Bu testlar avvalgi versiyada topilgan uchta xatolikni qaytarilishidan himoya qiladi:
  1. Modulni import qilish `.env` bo'lmasa jarayonni o'ldirardi (`exit(1)`).
  2. `YTDLP_OPTIONS["outtmpl"]` yo'l o'rniga `FieldInfo` repr'ini o'z ichiga olardi.
  3. Loglash ikkita konsol handler'i bilan sozlanib, har bir xabar ikki marta chiqardi.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from loguru import logger

from app.config.settings import ConfigurationError, Settings, get_settings, setup_logging
from tests.conftest import SettingsFactory


class TestImportSafety:
    """Modulni import qilish yon ta'sirsiz bo'lishi kerak."""

    def test_import_without_env_file_does_not_exit(self, tmp_path: Path) -> None:
        """`.env` bo'lmasa ham modul import qilinishi kerak (jarayon o'lmasin)."""
        script = "import app.config.settings as s; print(s.BASE_DIR.name)"
        # S603: buyruq to'liq nazorat ostida (sys.executable + konstanta skript).
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            cwd=Path(__file__).resolve().parent.parent,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
            check=False,
        )
        assert result.returncode == 0, f"import jarayonni o'ldirdi:\n{result.stderr}"

    def test_missing_bot_token_raises_instead_of_exiting(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """BOT_TOKEN bo'lmasa `SystemExit` emas, `ConfigurationError` ko'tarilsin."""
        # Haqiqiy `.env` o'qilmasligi uchun mavjud bo'lmagan yo'lga yo'naltiramiz.
        monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / "yoq.env")
        get_settings.cache_clear()

        with pytest.raises(ConfigurationError, match="BOT_TOKEN"):
            get_settings()


class TestYtdlpOptions:
    """yt-dlp sozlamalari to'g'ri hisoblanishi kerak."""

    def test_outtmpl_is_a_real_path(self, make_settings: SettingsFactory, tmp_path: Path) -> None:
        """`outtmpl` haqiqiy yuklash papkasiga ishora qilsin."""
        settings = make_settings()
        outtmpl = settings.YTDLP_OPTIONS["outtmpl"]

        assert outtmpl == str(tmp_path / "downloads" / "%(id)s.%(ext)s")
        # Regressiya: ilgari bu yerda `FieldInfo` repr'i bor edi.
        assert "annotation=" not in outtmpl
        assert "FieldInfo" not in outtmpl
        assert "description=" not in outtmpl

    def test_default_postprocessors_keep_video(self, make_settings: SettingsFactory) -> None:
        """Standart sozlamalar videoni audioga aylantirib yubormasligi kerak."""
        keys = {pp["key"] for pp in make_settings().YTDLP_OPTIONS["postprocessors"]}
        assert "FFmpegExtractAudio" not in keys

    def test_ffmpeg_location_wired_when_configured(self, make_settings: SettingsFactory) -> None:
        """`FFMPEG_BINARY_PATH` berilganda yt-dlp ga uzatilsin."""
        settings = make_settings(FFMPEG_BINARY_PATH="/usr/bin/ffmpeg")
        assert settings.YTDLP_OPTIONS["ffmpeg_location"] == "/usr/bin/ffmpeg"

    def test_instances_do_not_share_options_dict(self, make_settings: SettingsFactory) -> None:
        """Har bir obyektning o'z `YTDLP_OPTIONS` nusxasi bo'lsin."""
        first = make_settings()
        second = make_settings(MEDIA_DOWNLOAD_DIR=Path("/tmp/other"))  # noqa: S108
        assert first.YTDLP_OPTIONS["outtmpl"] != second.YTDLP_OPTIONS["outtmpl"]


class TestAdminIds:
    """`ADMIN_IDS` bir nechta formatni qabul qilishi kerak."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("[111,222]", [111, 222]),
            ("111,222", [111, 222]),
            ("111, 222 ", [111, 222]),
            ("[]", []),
            ("", []),
            ("777", [777]),
        ],
    )
    def test_parses_supported_formats(
        self, make_settings: SettingsFactory, raw: str, expected: list[int]
    ) -> None:
        assert make_settings(ADMIN_IDS=raw).ADMIN_IDS == expected

    def test_defaults_to_empty_list(self, make_settings: SettingsFactory) -> None:
        assert make_settings().ADMIN_IDS == []

    def test_rejects_malformed_json(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError, match="ADMIN_IDS"):
            make_settings(ADMIN_IDS="[111,")


class TestSecrets:
    """Maxfiy qiymatlar loglarga tushmasligi kerak."""

    def test_bot_token_is_masked_in_repr(self, make_settings: SettingsFactory) -> None:
        settings = make_settings(BOT_TOKEN="123456:SUPER-SECRET")
        assert "SUPER-SECRET" not in repr(settings)
        assert settings.BOT_TOKEN.get_secret_value() == "123456:SUPER-SECRET"

    def test_payment_keys_are_masked(self, make_settings: SettingsFactory) -> None:
        settings = make_settings(CLICK_SECRET_KEY="click-key", PAYME_SECRET_KEY="payme-key")
        rendered = repr(settings)
        assert "click-key" not in rendered
        assert "payme-key" not in rendered


class TestDirectories:
    """Kerakli papkalar avtomatik yaratilishi kerak."""

    def test_creates_runtime_directories(
        self, make_settings: SettingsFactory, tmp_path: Path
    ) -> None:
        settings = make_settings()
        assert settings.CACHE_DIR.is_dir()
        assert settings.MEDIA_DOWNLOAD_DIR.is_dir()
        assert settings.LOG_FILE_PATH.parent.is_dir()
        assert (tmp_path / "logs").is_dir()


class TestHelpers:
    """Yordamchi xossalar."""

    @pytest.mark.parametrize(
        ("env", "expected"),
        [("production", True), ("development", False), ("staging", False)],
    )
    def test_is_production(self, make_settings: SettingsFactory, env: str, expected: bool) -> None:
        assert make_settings(APP_ENV=env).is_production is expected

    def test_max_file_size_bytes(self, make_settings: SettingsFactory) -> None:
        assert make_settings(MAX_FILE_SIZE_MB=50).max_file_size_bytes == 50 * 1024 * 1024

    def test_rejects_invalid_app_env(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError, match="APP_ENV"):
            make_settings(APP_ENV="prod")

    def test_rejects_non_positive_file_size(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError, match="MAX_FILE_SIZE_MB"):
            make_settings(MAX_FILE_SIZE_MB=0)


class TestLogging:
    """Loglash sozlamalari."""

    def test_setup_logging_is_idempotent(self, tmp_path: Path) -> None:
        """Qayta chaqirilganda handler'lar to'planib qolmasligi kerak."""
        log_file = tmp_path / "logs" / "bot.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)

        setup_logging("INFO", log_file)
        first_ids = set(logger._core.handlers)  # type: ignore[attr-defined]
        setup_logging("INFO", log_file)
        second_ids = set(logger._core.handlers)  # type: ignore[attr-defined]

        assert len(first_ids) == len(second_ids) == 2  # stderr + fayl
        assert not (first_ids & second_ids), "eski handler'lar o'chirilmagan"

    @pytest.mark.parametrize(("diagnose", "leaked"), [(False, False), (True, True)])
    def test_diagnose_controls_variable_leakage(
        self, tmp_path: Path, diagnose: bool, leaked: bool
    ) -> None:
        """`diagnose=False` traceback ichidagi maxfiy qiymatlarni yashirsin.

        Ishlab chiqarishda bu yoqilgan bo'lsa, bot tokeni yoki DB paroli
        traceback bilan birga log fayliga yozilib qolishi mumkin.
        """
        log_file = tmp_path / "logs" / "bot.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        setup_logging("DEBUG", log_file, diagnose=diagnose)

        # Maxfiy qiymat xato yuz bergan SATRDA ishlatilishi kerak — loguru
        # `diagnose` rejimida aynan shunday o'zgaruvchilarni izohlab chiqaradi.
        def crash() -> None:
            bot_token = "SUPER-SECRET-TOKEN"
            bot_token.bunday_atribut_yoq  # type: ignore[attr-defined]  # noqa: B018

        try:
            crash()
        except AttributeError:
            logger.exception("kutilmagan xatolik")

        logger.remove()  # `enqueue=True` sink'ini yopib, buferni faylga yozish
        assert ("SUPER-SECRET-TOKEN" in log_file.read_text(encoding="utf-8")) is leaked


class TestGetSettings:
    """`get_settings()` keshlanishi kerak."""

    def test_returns_cached_instance(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setenv("BOT_TOKEN", "123456:TEST-TOKEN")
        monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
        monkeypatch.setenv("MEDIA_DOWNLOAD_DIR", str(tmp_path / "downloads"))
        monkeypatch.setenv("LOG_FILE_PATH", str(tmp_path / "logs" / "bot.log"))

        assert get_settings() is get_settings()
