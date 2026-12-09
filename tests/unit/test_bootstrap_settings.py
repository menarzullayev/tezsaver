"""Bootstrap sozlamalari: `.env` dan o'qish, validatsiya va yon ta'sirsizlik.

Bu qatlamda faqat bazaga va Redis'ga yetib borish uchun kerak bo'lgan
qiymatlar qoladi — qolganlari `app.modules.settings.domain.registry` da (dinamik).
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import ClassVar

import pytest
import structlog
from pydantic import ValidationError

from app.main import main, make_bot
from app.shared.config.settings import BASE_DIR, BootstrapSettings
from app.shared.core.errors import ConfigurationError
from tests.conftest import SettingsFactory, subprocess_env

pytestmark = pytest.mark.unit


def _close_logs() -> None:
    """`setup_logging` qo'shgan fayl handlerlarini yopib, olib tashlaydi."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            handler.close()


class TestImportSafety:
    """Modulni import qilish jarayonni o'ldirmasligi kerak."""

    def test_import_without_env_file_does_not_exit(self, tmp_path: Path) -> None:
        """`.env` bo'lmagan papkadan import qilish muvaffaqiyatli tugashi kerak."""
        result = subprocess.run(
            [sys.executable, "-c", "import app.shared.config.settings as m; print(m.BASE_DIR)"],
            cwd=tmp_path,
            env=subprocess_env(project_root=BASE_DIR),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr

    def test_missing_bot_token_raises_validation_error(self) -> None:
        """Token bo'lmasa `SystemExit` emas, tekshiriladigan xatolik ko'tarilsin."""
        with pytest.raises(ValidationError) as exc_info:
            BootstrapSettings(_env_file=None)
        assert "BOT_TOKEN" in str(exc_info.value)

    def test_get_settings_wraps_validation_error(self, tmp_path: Path) -> None:
        """`get_settings()` xom pydantic xatosini `ConfigurationError` ga o'raydi.

        Alohida jarayonda ishga tushiriladi, chunki `lru_cache` holati
        izolyatsiya talab qiladi.

        `BOT_TOKEN` ataylab yaroqsiz qilib beriladi. Ilgari test shunchaki
        `.env` da token yo'qligiga tayanardi va shu sababli ishlaydigan
        deploy'da yiqilardi — muhit o'zgaruvchisi `.env` dan ustun turadi,
        shuning uchun natija endi mashinaga bog'liq emas.
        """
        script = "\n".join(
            [
                "from app.shared.config.settings import ConfigurationError, get_settings",
                "try:",
                "    get_settings()",
                "except ConfigurationError as exc:",
                "    assert 'BOT_TOKEN' in str(exc)",
                "    print('OK')",
            ]
        )
        result = subprocess.run(  # noqa: S603 — sobit argumentlar, foydalanuvchi kiritmasi yo'q
            [sys.executable, "-c", script],
            cwd=tmp_path,
            env=subprocess_env(
                project_root=BASE_DIR,
                HOME=str(tmp_path),
                BOT_TOKEN="ikki-nuqtasiz-yaroqsiz-token",
                DATA_DIR=str(tmp_path / "data"),
                LOG_FILE_PATH=str(tmp_path / "logs" / "bot.log"),
            ),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        assert "OK" in result.stdout


class TestAdminIds:
    """Birinchi admin usiz admin panelga umuman kirib bo'lmaydi."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("[1, 2]", [1, 2]),
            ("1,2", [1, 2]),
            (" 3 , 4 ", [3, 4]),
            ("[]", []),
            ("", []),
            ("7", [7]),
        ],
    )
    def test_parses_supported_formats(
        self, make_settings: SettingsFactory, raw: str, expected: list[int]
    ) -> None:
        assert make_settings(BOOTSTRAP_ADMIN_IDS=raw).BOOTSTRAP_ADMIN_IDS == expected

    def test_defaults_to_empty_list(self, make_settings: SettingsFactory) -> None:
        assert make_settings().BOOTSTRAP_ADMIN_IDS == []

    def test_rejects_malformed_json(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError, match="JSON"):
            make_settings(BOOTSTRAP_ADMIN_IDS="[1, 2")

    def test_rejects_json_object(self, make_settings: SettingsFactory) -> None:
        """JSON obyekt berilsa tushunarli xabar chiqsin, `int()` xatosi emas."""
        with pytest.raises(ValueError, match="ro'yxat bo'lishi kerak"):
            make_settings(BOOTSTRAP_ADMIN_IDS='{"a": 1}')

    def test_rejects_non_numeric_entry(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError, match="butun sonlardan"):
            make_settings(BOOTSTRAP_ADMIN_IDS="1,abc")


class TestProductionGuards:
    """Production muhitida xavfli nosozlik bayroqlari majburan o'chiriladi."""

    def test_diagnose_and_echo_are_forced_off(self, make_settings: SettingsFactory) -> None:
        """`.env` da qolib ketgan `true` production'da kuchga kirmasligi kerak.

        `LOG_DIAGNOSE` traceback ichidagi o'zgaruvchilarni — jumladan bot
        tokenini — log fayliga yozadi, `DB_ECHO` esa har bir SQL so'rovni
        parametrlari bilan chiqaradi.
        """
        settings = make_settings(APP_ENV="production", LOG_DIAGNOSE=True, DB_ECHO=True)

        assert settings.LOG_DIAGNOSE is False
        assert settings.DB_ECHO is False
        assert settings.unsafe_flags_disabled == ("LOG_DIAGNOSE", "DB_ECHO")

    def test_development_leaves_them_alone(self, make_settings: SettingsFactory) -> None:
        """Nosozlik qidirish uchun ular aynan lokalda kerak."""
        settings = make_settings(APP_ENV="development", LOG_DIAGNOSE=True, DB_ECHO=True)

        assert settings.LOG_DIAGNOSE is True
        assert settings.DB_ECHO is True
        assert settings.unsafe_flags_disabled == ()

    def test_production_without_the_flags_reports_nothing(
        self, make_settings: SettingsFactory
    ) -> None:
        """Ogohlantirish faqat haqiqatan o'chirilganda chiqishi kerak."""
        settings = make_settings(APP_ENV="production")

        assert settings.unsafe_flags_disabled == ()


class TestSecrets:
    """Maxfiy qiymatlar loglarda ochilib qolmasligi kerak."""

    def test_bot_token_is_masked_in_repr(self, make_settings: SettingsFactory) -> None:
        settings = make_settings(BOT_TOKEN="7777:SUPER-MAXFIY")
        assert "SUPER-MAXFIY" not in repr(settings)
        assert settings.BOT_TOKEN.get_secret_value() == "7777:SUPER-MAXFIY"

    def test_token_absent_from_model_dump(self, make_settings: SettingsFactory) -> None:
        settings = make_settings(BOT_TOKEN="7777:SUPER-MAXFIY")
        assert "SUPER-MAXFIY" not in str(settings.model_dump())


class TestDirectories:
    def test_creates_runtime_directories(
        self, make_settings: SettingsFactory, tmp_path: Path
    ) -> None:
        settings = make_settings()
        assert settings.download_dir.is_dir()
        assert settings.cache_dir.is_dir()
        assert settings.LOG_FILE_PATH.parent.is_dir()

    def test_directories_derive_from_data_dir(
        self, make_settings: SettingsFactory, tmp_path: Path
    ) -> None:
        """Bitta `DATA_DIR` o'zgartirilsa, ikkalasi ham ko'chishi kerak."""
        custom = tmp_path / "boshqa"
        settings = make_settings(DATA_DIR=custom)
        assert settings.download_dir == custom / "downloads"
        assert settings.cache_dir == custom / "cache"


class TestHelpers:
    @pytest.mark.parametrize(
        ("env", "expected"),
        [("production", True), ("development", False), ("staging", False)],
    )
    def test_is_production(self, make_settings: SettingsFactory, env: str, expected: bool) -> None:
        assert make_settings(APP_ENV=env).is_production is expected

    def test_rejects_invalid_app_env(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError):
            make_settings(APP_ENV="qandaydir")

    def test_rejects_non_positive_pool_size(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValueError):
            make_settings(DB_POOL_SIZE=0)


class TestScope:
    """Bootstrap qatlami faqat zarurini o'z ichiga olishi kerak."""

    def test_does_not_contain_tunable_business_values(self) -> None:
        """Biznes qiymatlari bazaga ko'chirilgan — bu yerda qolmasligi kerak."""
        forbidden = {
            "MAX_FILE_SIZE_MB",
            "PRO_ACCOUNT_PRICE",
            "PRO_ACCOUNT_MONTHS",
            "YTDLP_OPTIONS",
            "CLICK_SECRET_KEY",
            "PAYME_SECRET_KEY",
            "ADMIN_IDS",
        }
        assert not (forbidden & set(BootstrapSettings.model_fields))

    def test_keeps_only_connection_and_process_fields(self) -> None:
        """Har bir bootstrap maydoni yo ulanish, yo jarayon darajasidagi bo'lsin."""
        allowed = {
            "BOT_TOKEN",
            "BOT_USERNAME",
            "BOT_API_URL",
            "APP_ENV",
            "BOOTSTRAP_ADMIN_IDS",
            "DB_URL",
            "DB_SYNC_URL",
            "DB_POOL_SIZE",
            "DB_MAX_OVERFLOW",
            "DB_ECHO",
            "REDIS_URL",
            "DATA_DIR",
            "LOG_FILE_PATH",
            # LOG_LEVEL va LOG_DIAGNOSE reyestrda bo'la olmaydi: loglash
            # `get_settings()` ichida, bazaga ulanishdan oldin sozlanadi.
            "LOG_LEVEL",
            "LOG_DIAGNOSE",
        }
        assert set(BootstrapSettings.model_fields) == allowed


class TestEnvExample:
    """`.env.example` va model bir-biridan uzoqlashib ketmasligi kerak."""

    @staticmethod
    def _documented_keys() -> set[str]:
        import re

        text = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
        return {match.group(1) for match in re.finditer(r"^([A-Z_]+)=", text, re.MULTILINE)}

    def test_every_field_is_documented(self) -> None:
        missing = set(BootstrapSettings.model_fields) - self._documented_keys()
        assert not missing, f".env.example da yo'q: {sorted(missing)}"

    #: Ilova o'qimaydigan, lekin `.env` da saqlanadigan kalitlar.
    #: `deploy/bot-api.sh` ularni lokal Bot API konteyneri uchun o'qiydi.
    #: Ular `BootstrapSettings` ga qo'shilmaydi — Python kodi ularga tegmaydi.
    NON_APP_KEYS: ClassVar[set[str]] = {"TELEGRAM_API_ID", "TELEGRAM_API_HASH"}

    def test_no_stale_keys(self) -> None:
        extra = self._documented_keys() - set(BootstrapSettings.model_fields)
        extra -= self.NON_APP_KEYS
        assert not extra, f".env.example da ortiqcha: {sorted(extra)}"

    def test_non_app_keys_stay_out_of_the_model(self) -> None:
        """Ular sozlama emas — modelga sudralib kirmasin."""
        assert not (self.NON_APP_KEYS & set(BootstrapSettings.model_fields))

    def test_secrets_are_left_empty(self) -> None:
        """Namunada haqiqiy token bo'lmasligi kerak."""
        text = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.startswith("BOT_TOKEN="):
                assert line.strip() == "BOT_TOKEN=", "namunada token qoldirilgan"


class TestTokenValidation:
    """Bo'sh yoki shaklsiz token ishga tushishda rad etiladi.

    Topilgan sana: 2026-09-04, birinchi deploy'da. `.env` ichida `BOT_TOKEN=`
    bo'sh qoldirilganda ilova muammosiz ishga tushardi va faqat birinchi
    Telegram so'rovida 401 bilan yiqilardi — sabab noaniq.
    """

    def test_empty_token_is_rejected(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValidationError, match="BOT_TOKEN"):
            make_settings(BOT_TOKEN="")

    def test_whitespace_token_is_rejected(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValidationError, match="BOT_TOKEN"):
            make_settings(BOT_TOKEN="   ")

    def test_token_without_colon_is_rejected(self, make_settings: SettingsFactory) -> None:
        with pytest.raises(ValidationError, match="BOT_TOKEN"):
            make_settings(BOT_TOKEN="faqat-harflar")

    def test_valid_token_passes(self, make_settings: SettingsFactory) -> None:
        settings = make_settings(BOT_TOKEN="123456:ABC-DEF")
        assert settings.BOT_TOKEN.get_secret_value() == "123456:ABC-DEF"

    def test_startup_error_does_not_leak_the_token(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """`get_settings()` xatosida token qiymati ko'rinmasligi kerak.

        Pydantic har bir xatoga `input_value=...` ni qo'shadi. Bu xabar
        `main.py` da stderr'ga chiqadi va log fayliga tushadi, ya'ni noto'g'ri
        yozilgan token o'sha yerda qolib ketardi. CLAUDE.md xavfsizlik qoidasi
        buni taqiqlaydi.
        """
        from app.shared.config.settings import ConfigurationError, get_settings

        secret = "MAXFIY-QIYMAT-KORINMASIN"
        monkeypatch.setenv("BOT_TOKEN", secret)
        monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("LOG_FILE_PATH", str(tmp_path / "logs" / "bot.log"))
        get_settings.cache_clear()

        with pytest.raises(ConfigurationError) as caught:
            get_settings()
        get_settings.cache_clear()

        assert "BOT_TOKEN" in str(caught.value)
        assert secret not in str(caught.value)


class TestDiagnoseIsOffByDefault:
    """Traceback ichidagi maxfiy qiymatlar sukut bo'yicha yozilmaydi.

    Ilgari `diagnose` muhit yorlig'iga bog'langan edi (`not is_production`),
    ya'ni `APP_ENV=development` bilan ishlayotgan har qanday nusxa — jumladan
    haqiqiy token bilan — bot tokenini va baza parolini log fayliga yozardi.
    Endi bu alohida, ataylab yoqiladigan kalit.
    """

    def test_default_is_off(self, make_settings: SettingsFactory) -> None:
        assert make_settings().LOG_DIAGNOSE is False

    def test_development_env_does_not_enable_it(self, make_settings: SettingsFactory) -> None:
        """Asosiy nuqta: muhit yorlig'i endi diagnose'ni yoqmaydi."""
        assert make_settings(APP_ENV="development").LOG_DIAGNOSE is False
        assert make_settings(APP_ENV="staging").LOG_DIAGNOSE is False

    def test_can_be_enabled_explicitly(self, make_settings: SettingsFactory) -> None:
        assert make_settings(LOG_DIAGNOSE=True).LOG_DIAGNOSE is True

    def test_secrets_stay_out_of_the_log_file(self, tmp_path: Path) -> None:
        """Sukut sozlamada istisno yozilganda parol log faylida bo'lmasligi kerak."""
        from app.shared.config.settings import setup_logging

        log_file = tmp_path / "bot.log"
        setup_logging("DEBUG", log_file, diagnose=False)

        secret = "PAROL-KORINMASIN-42"

        def _boom(password: str) -> None:
            raise RuntimeError("sinov xatosi")

        try:
            _boom(secret)
        except RuntimeError:
            structlog.get_logger("test").exception("istisno")

        _close_logs()
        contents = log_file.read_text(encoding="utf-8")
        assert "sinov xatosi" in contents, "istisno umuman yozilmadi"
        assert secret not in contents

    def test_enabling_diagnose_does_expose_values(self, tmp_path: Path) -> None:
        """Kalit yoqilganda qiymatlar ko'rinadi — ya'ni xavf haqiqiy, shuning
        uchun sukut o'chiq."""
        from app.shared.config.settings import setup_logging

        log_file = tmp_path / "bot.log"
        setup_logging("DEBUG", log_file, diagnose=True)

        secret = "PAROL-KORINADI-42"

        def _boom(password: str) -> None:
            raise RuntimeError("sinov xatosi")

        try:
            _boom(secret)
        except RuntimeError:
            structlog.get_logger("test").exception("istisno")

        _close_logs()
        assert secret in log_file.read_text(encoding="utf-8")


class TestFixtureIsolation:
    """Test fixture'i haqiqiy infratuzilmaga ishora qilmasligi kerak.

    Topilgan sana: 2026-09-04, CI'da. `bootstrap_settings` sukut qiymatlarni
    saqlab qolgan edi: `DB_URL` ishlab chiqarish MySQL'iga, `REDIS_URL` esa
    `localhost:6379` ga. Bu mashinada 6379 da butunlay begona loyihaning
    Redis'i turgani uchun test lokalda "o'tardi" — aslida o'sha begona
    Redis'ga yozardi. CI'da 6379 bo'sh bo'lgani uchun yiqildi va shu bilan
    haqiqatni ochdi.
    """

    def test_database_is_not_a_real_server(self, bootstrap_settings: BootstrapSettings) -> None:
        """Test bazasi SQLite fayli yoki CI'ning `DATABASE_URL` i (db-matrix); prod emas."""
        url = bootstrap_settings.DB_URL
        ci_url = os.environ.get("DATABASE_URL")
        assert url.startswith("sqlite") or (ci_url is not None and url == ci_url), url
        assert "root:password" not in url, "sukut prod URL testga tushdi"

    def test_redis_is_the_test_instance(self, bootstrap_settings: BootstrapSettings) -> None:
        assert ":6379" not in bootstrap_settings.REDIS_URL, (
            "6379 boshqa loyihalarning Redis'i — testlar unga tegmasligi kerak"
        )

    def test_paths_are_temporary(self, bootstrap_settings: BootstrapSettings) -> None:
        """Log va ma'lumot fayllari repo ichiga yozilmasin."""
        assert str(BASE_DIR) not in str(bootstrap_settings.DATA_DIR)
        assert str(BASE_DIR) not in str(bootstrap_settings.LOG_FILE_PATH)


class TestBotConstruction:
    """`make_bot` — lokal Bot API serveriga ulanish.

    URL shabloni noto'g'ri bo'lsa har bir chaqiruv yiqiladi, ya'ni bot
    umuman ishlamaydi. Bu tarmoqsiz tekshiriladi: faqat qurilgan manzil.
    """

    def test_default_uses_telegram(self, bootstrap_settings: BootstrapSettings) -> None:
        bot = make_bot(bootstrap_settings)
        assert "api.telegram.org" in bot.session.api.base

    def test_local_server_url_is_built_for_both_methods_and_files(
        self, bootstrap_settings: BootstrapSettings
    ) -> None:
        """Fayl manzili alohida shablon — u yodda qolmasa yuklab bo'lmaydi."""
        local = bootstrap_settings.model_copy(update={"BOT_API_URL": "http://127.0.0.1:8082/"})
        bot = make_bot(local)

        assert bot.session.api.base == "http://127.0.0.1:8082/bot{token}/{method}"
        assert bot.session.api.file == "http://127.0.0.1:8082/file/bot{token}/{path}"

    def test_trailing_slash_does_not_double_up(self, bootstrap_settings: BootstrapSettings) -> None:
        without = make_bot(bootstrap_settings.model_copy(update={"BOT_API_URL": "http://x:8082"}))
        with_slash = make_bot(
            bootstrap_settings.model_copy(update={"BOT_API_URL": "http://x:8082/"})
        )
        assert without.session.api.base == with_slash.session.api.base


class TestCliEntryPoint:
    """`main()` — sozlama xatosi tushunarli chiqishi kerak.

    Konfiguratsiya xatosi eng ko'p uchraydigan ishga tushmaslik sababi;
    traceback o'rniga bitta satr va nolga teng bo'lmagan kod berilishi
    kerak, aks holda systemd qayta-qayta urinaveradi.
    """

    def test_configuration_error_prints_and_fails(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        async def _boom() -> None:
            raise ConfigurationError("Konfiguratsiya xatosi: BOT_TOKEN yo'q")

        monkeypatch.setattr("app.main.run", _boom)
        code = main()

        assert code == 1
        assert "BOT_TOKEN" in capsys.readouterr().err

    def test_clean_run_returns_zero(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def _fine() -> None:
            return None

        monkeypatch.setattr("app.main.run", _fine)
        assert main() == 0

    def test_keyboard_interrupt_is_a_clean_stop(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def _stop() -> None:
            raise KeyboardInterrupt

        monkeypatch.setattr("app.main.run", _stop)
        assert main() == 0
