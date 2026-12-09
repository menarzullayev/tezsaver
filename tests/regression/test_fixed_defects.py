"""Regressiya: tuzatilgan xatoliklar qaytmasligi kerak.

Har bir test — haqiqatan yuz bergan nosozlik. Sarlavhada muammo qanday
namoyon bo'lgani yozilgan, shuning uchun test yiqilsa nima buzilgani darhol
tushunarli bo'ladi.
"""

from __future__ import annotations

import inspect
import json
import logging
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import structlog
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.schema import CreateTable

from app.infrastructure.container import Container
from app.models import Base
from app.modules.download.infrastructure.download_service import DownloadService
from app.modules.download.infrastructure.model import Download
from app.modules.download.infrastructure.url_parser import parse
from app.modules.limits.infrastructure.service import _CONCURRENT_KEY as USER_CONCURRENT_KEY
from app.modules.limits.infrastructure.service import (
    _GLOBAL_CONCURRENT_KEY as GLOBAL_CONCURRENT_KEY,
)
from app.modules.limits.infrastructure.service import LimitService
from app.modules.settings.domain.registry import get_spec
from app.modules.settings.infrastructure.service import SettingsService
from app.modules.users.infrastructure.model import User
from app.modules.users.infrastructure.service import UserService
from app.shared.config.settings import BASE_DIR, BootstrapSettings, setup_logging
from app.shared.core.errors import (
    BotBusyError,
    ConcurrencyLimitError,
    DailyLimitReachedError,
    UnsupportedUrlError,
)
from tests.conftest import BOOTSTRAP_ADMIN_ID, subprocess_env
from tests.support.telegram_server import TelegramState
from tests.support.updates import make_callback, make_message

pytestmark = pytest.mark.regression


def _flush_logs() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()


def _close_logs() -> None:
    """`setup_logging` qo'shgan fayl handlerlarini yopib, olib tashlaydi."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            handler.close()


def _requirement_lines(group: str = "prod") -> list[str]:
    """`pyproject.toml` dagi bog'liqliklar (`prod` yoki `dev` guruhi)."""
    data = tomllib.loads((BASE_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    if group == "dev":
        dev: list[str] = data["dependency-groups"]["dev"]
        return dev
    prod: list[str] = data["project"]["dependencies"]
    return prod


class TestDependencyInstall:
    """`mysqlclient` C kompilyator talab qilgani uchun butun o'rnatish uzilardi."""

    def test_mysqlclient_is_not_a_requirement(self) -> None:
        """Izohda eslatilishi mumkin, lekin o'rnatiladigan paket bo'lmasligi kerak."""
        installed = [line for line in _requirement_lines() if "mysqlclient" in line]
        assert not installed, (
            "mysqlclient C kompilyator va MySQL header fayllarini talab qiladi; "
            f"toza konteynerda `pip install` butunlay uziladi: {installed}"
        )

    def test_mysql_driver_is_asyncmy_only(self) -> None:
        """MySQL uchun yagona drayver asyncmy (0008.43); aiomysql va PyMySQL yo'q."""
        lines = _requirement_lines()
        assert any(line.startswith("asyncmy==") for line in lines)
        assert not any(line.lower().startswith(("aiomysql", "pymysql")) for line in lines)

    def test_curl_cffi_extra_is_requested(self) -> None:
        """Usiz Instagram va TikTok ekstraktorlari ishlamaydi."""
        assert any(line.startswith("yt-dlp[curl-cffi]==") for line in _requirement_lines())

    def test_every_dependency_is_pinned(self) -> None:
        """Qadalmagan versiya deploy natijasini oldindan aytib bo'lmas qiladi."""
        for line in _requirement_lines() + _requirement_lines("dev"):
            assert "==" in line, f"versiya qadalmagan: {line}"


class TestImportSideEffects:
    """Modul import qilinganda `exit(1)` chaqirilar edi."""

    def test_importing_settings_does_not_exit(self, tmp_path: Path) -> None:
        result = subprocess.run(
            [sys.executable, "-c", "import app.shared.config.settings"],
            cwd=tmp_path,
            env=subprocess_env(project_root=BASE_DIR),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr

    @pytest.mark.parametrize(
        "module",
        ["app.shared.config.settings", "app.worker", "app.main", "app.infrastructure.container"],
    )
    def test_module_imports_without_env(self, module: str, tmp_path: Path) -> None:
        """Modul darajasida `get_settings()` chaqirilsa import `.env` ni talab qilardi."""
        result = subprocess.run(  # noqa: S603 — sobit argumentlar
            [sys.executable, "-c", f"import {module}"],
            cwd=tmp_path,
            env=subprocess_env(project_root=BASE_DIR),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr

    def test_no_module_calls_sys_exit_at_import(self) -> None:
        """Hech bir modul import paytida jarayonni to'xtatmasligi kerak."""
        from app.shared.config import settings as settings_module

        source = inspect.getsource(settings_module)
        assert "exit(" not in source.replace("SystemExit", "")


class TestYtdlpOutputTemplate:
    """`outtmpl` klass tanasida qurilgani uchun `FieldInfo` repr'ini o'z ichiga olardi."""

    async def test_template_contains_no_field_info(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        from app.modules.download.infrastructure.extractor import Extractor

        extractor = Extractor(settings_service, tmp_path)
        options = await extractor.build_options(platform="youtube", quality="720p")
        outtmpl = str(options["outtmpl"])
        assert "FieldInfo" not in outtmpl
        assert "annotation=" not in outtmpl
        assert "description=" not in outtmpl


class TestAudioPostprocessor:
    """`FFmpegExtractAudio` standart bo'lgani uchun har video yuklashda ovoz ajratilardi."""

    async def test_video_download_keeps_video(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        from app.modules.download.infrastructure.extractor import Extractor

        options = await Extractor(settings_service, tmp_path).build_options(
            platform="youtube", quality="720p"
        )
        keys = [p.get("key") for p in options.get("postprocessors", [])]
        assert "FFmpegExtractAudio" not in keys


class TestLoggingSetup:
    """Ikkita konsol handler qo'shilgani uchun har xabar ikki marta chiqardi."""

    def test_setup_is_idempotent(self, tmp_path: Path) -> None:
        from app.shared.config.settings import setup_logging

        log_file = tmp_path / "bot.log"
        setup_logging("INFO", log_file)
        setup_logging("INFO", log_file)
        structlog.get_logger("test").info("takrorlanmasligi kerak")
        _flush_logs()

        content = log_file.read_text(encoding="utf-8")
        assert content.count("takrorlanmasligi kerak") == 1

    def test_diagnose_off_keeps_secrets_out_of_logs(self, tmp_path: Path) -> None:
        """`diagnose=True` traceback ichidagi tokenlarni log fayliga yozardi."""
        from app.shared.config.settings import setup_logging

        log_file = tmp_path / "bot.log"
        setup_logging("DEBUG", log_file, diagnose=False)

        def leak() -> None:
            maxfiy_token = "SUPER-MAXFIY-TOKEN"  # noqa: F841
            raise ValueError("sinov")

        try:
            leak()
        except ValueError:
            structlog.get_logger("test").exception("xatolik")
        _flush_logs()

        assert "SUPER-MAXFIY-TOKEN" not in log_file.read_text(encoding="utf-8")


class TestMutableDefaults:
    """Reyestrning standart ro'yxati chaqiruvchiga berilib, o'zgartirilardi."""

    def test_default_list_is_copied(self) -> None:
        spec = get_spec("platforms.enabled")
        first = spec.copy_default()
        first.append("myspace")
        assert "myspace" not in spec.copy_default()

    async def test_service_returns_isolated_list(self, settings_service: SettingsService) -> None:
        first = await settings_service.get_list("platforms.enabled")
        first.clear()
        assert await settings_service.get_list("platforms.enabled")


class TestMediaIdInjection:
    """Qobiq metabelgilari `media_id` orqali fayl nomiga va ffmpeg'ga o'tardi."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.youtube.com/watch?v=$(rm -rf /)",
            "https://www.youtube.com/watch?v=`id`",
            "https://www.youtube.com/watch?v=a;rm -rf /",
            "https://www.youtube.com/watch?v=a|whoami",
            "https://www.youtube.com/watch?v=../../etc/passwd",
        ],
    )
    def test_dangerous_identifiers_are_rejected(self, url: str) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse(url)

    def test_control_characters_are_rejected(self) -> None:
        with pytest.raises(UnsupportedUrlError):
            parse("https://www.youtube.com/watch?v=abc\x00evil")


class TestPrimaryKeyPortability:
    """`BigInteger` avtoinkrement SQLite'da har qanday `INSERT` ni yiqitardi."""

    @pytest.mark.parametrize(
        "table_name",
        ["users", "downloads", "media_cache", "payments", "sponsors", "placements"],
    )
    def test_sqlite_pk_is_integer(self, table_name: str) -> None:
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=sqlite.dialect()))
        pk_line = next(line for line in ddl.splitlines() if line.strip().startswith("id "))
        assert "BIGINT" not in pk_line

    @pytest.mark.parametrize("table_name", ["users", "downloads", "media_cache"])
    def test_mysql_pk_stays_bigint(self, table_name: str) -> None:
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=mysql.dialect()))
        pk_line = next(line for line in ddl.splitlines() if line.strip().startswith("id "))
        assert "BIGINT" in pk_line


class TestLostUpdate:
    """`session.refresh()` commitdan oldin chaqirilib, yangilanishni yo'q qilardi."""

    async def test_profile_update_is_persisted(
        self,
        user_service: UserService,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        await user_service.get_or_create(555_001, username="eski")
        await user_service.get_or_create(555_001, username="yangi")

        async with session_factory() as session:
            user = (await session.execute(select(User).where(User.tg_id == 555_001))).scalar_one()
        assert user.username == "yangi"


class TestGateFailureHandling:
    """Keng `except Exception` gate'ni jimgina butunlay o'chirib qo'yardi."""

    def test_only_transport_errors_fail_open(self) -> None:
        from app.modules.sponsors.infrastructure import gate_service

        source = inspect.getsource(gate_service.GateService._is_member_cached)
        assert "TelegramAPIError" in source, "tarmoq xatosi aniq ko'rsatilishi kerak"
        assert "raise" in source, "boshqa xatoliklar yutib yuborilmasligi kerak"


class TestRouterReuse:
    """Modul darajasidagi `Router` ikkinchi `Dispatcher` ga ulanmas edi."""

    def test_each_call_returns_a_fresh_router(self) -> None:
        from app.modules.admin.presentation import handlers as admin
        from app.modules.download.presentation import handlers as download
        from app.modules.users.presentation import common
        from app.modules.users.presentation import handlers as user_settings

        for module in (admin, common, download, user_settings):
            first = module.build_router()
            second = module.build_router()
            assert first is not second

    def test_two_dispatchers_can_be_built(self, container: Container) -> None:
        from aiogram.fsm.storage.memory import MemoryStorage

        from app.main import build_dispatcher

        build_dispatcher(container, storage=MemoryStorage())
        build_dispatcher(container, storage=MemoryStorage())


class TestPlatformLabels:
    """`capitalize()` "Youtube" va "Tiktok" ko'rinishida noto'g'ri yozardi."""

    def test_brand_names_are_correct(self) -> None:
        from app.modules.settings.domain.registry import PLATFORM_LABELS

        assert PLATFORM_LABELS["youtube"] == "YouTube"
        assert PLATFORM_LABELS["tiktok"] == "TikTok"
        assert PLATFORM_LABELS["vk"] == "VK"

    def test_every_platform_has_a_label(self) -> None:
        from app.modules.settings.domain.registry import PLATFORM_CHOICES, PLATFORM_LABELS

        assert set(PLATFORM_CHOICES) <= set(PLATFORM_LABELS)


class TestTrimAccuracy:
    """`-c copy` kesimni kalit kadrga tortib, so'ralgan oraliqni bermasdi."""

    def test_accurate_mode_is_the_default(self) -> None:
        assert get_spec("downloader.trim_accurate").default is True

    async def test_accurate_trim_matches_request(self, sample_video: Path, tmp_path: Path) -> None:
        from app.modules.download.infrastructure.media_tools import (
            TrimRequest,
            probe_duration,
            trim,
        )

        result = await trim(
            TrimRequest(sample_video, tmp_path / "out.mp4", 2.0, 6.0), accurate=True
        )
        duration = await probe_duration(result)
        assert duration is not None and 3.7 <= duration <= 4.3


class TestRequirementsCompleteness:
    """CI muntazam yiqilardi: paket faqat lokal venv'da bo'lib, requirements'da yo'q edi."""

    @staticmethod
    def _pinned() -> set[str]:
        """`pyproject.toml` dagi barcha qadalgan paket nomlari."""
        # `paket==1.2.3` yoki `paket[extra]==1.2.3`
        return {
            line.split("==")[0].split("[")[0].strip().lower()
            for line in _requirement_lines() + _requirement_lines("dev")
        }

    def test_test_time_imports_are_declared(self) -> None:
        """Testlar import qiladigan tashqi paketlar requirements'da bo'lishi shart.

        Bu ro'yxat CI xatoliklaridan kelib chiqqan: `aiosqlite` faqat venv'da
        bor edi, natijada har push'da uchala test job yiqilardi.
        """
        required = {
            "aiogram",
            "aiosqlite",
            "sqlalchemy",
            "redis",
            "arq",
            "pytest",
            "pytest-asyncio",
            "pyyaml",
            "aiohttp",
        }
        missing = required - self._pinned()
        assert not missing, f"requirements'da yo'q, lekin testlar ishlatadi: {sorted(missing)}"

    def test_runtime_async_db_needs_greenlet(self) -> None:
        """SQLAlchemy async greenlet'siz runtime'da yiqiladi — u prod paketi."""
        prod = {line.split("==")[0].split("[")[0].strip().lower() for line in _requirement_lines()}
        assert "greenlet" in prod, "greenlet prod bog'liqliklarida bo'lishi kerak (dev emas)"


class TestBootstrapAdminIdsFromEnvironment:
    """Yagona admin ID muhit o'zgaruvchisi orqali berilganda ishlashi kerak.

    Topilgan sana: 2026-09-04, birinchi haqiqiy deploy'da. `.env` ichida
    `BOOTSTRAP_ADMIN_IDS=1808327630` yozilganda `alembic upgrade` yiqildi:
    pydantic-settings murakkab tipni avval JSON sifatida o'qiydi, shuning uchun
    qiymat validatorga satr emas, `int` bo'lib yetib keladi.

    Mavjud testlar buni ko'rmagan edi, chunki ular qiymatni **kwarg** sifatida
    uzatadi — kwarg esa JSON bosqichini chetlab o'tadi. Shuning uchun bu yerda
    ataylab haqiqiy muhit o'zgaruvchisi ishlatiladi.
    """

    @staticmethod
    def _settings(monkeypatch: pytest.MonkeyPatch, raw: str) -> BootstrapSettings:
        monkeypatch.setenv("BOT_TOKEN", "1:TEST")
        monkeypatch.setenv("BOOTSTRAP_ADMIN_IDS", raw)
        # `.env` fayli mavjud bo'lsa ham muhit o'zgaruvchisi ustun turadi.
        return BootstrapSettings()

    def test_single_id_as_bare_number(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """`.env.example` da hujjatlashtirilgan format: 123456789."""
        settings = self._settings(monkeypatch, "1808327630")
        assert settings.BOOTSTRAP_ADMIN_IDS == [1808327630]

    def test_comma_separated(self, monkeypatch: pytest.MonkeyPatch) -> None:
        settings = self._settings(monkeypatch, "123,456")
        assert settings.BOOTSTRAP_ADMIN_IDS == [123, 456]

    def test_json_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        settings = self._settings(monkeypatch, "[123, 456]")
        assert settings.BOOTSTRAP_ADMIN_IDS == [123, 456]

    def test_empty_stays_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        settings = self._settings(monkeypatch, "")
        assert settings.BOOTSTRAP_ADMIN_IDS == []

    def test_all_documented_formats_agree(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """`.env.example` uchta formatni va'da qiladi — uchalasi ham ishlasin."""
        promised = ["123456789", "123,456", "[123,456]"]
        for raw in promised:
            settings = self._settings(monkeypatch, raw)
            assert settings.BOOTSTRAP_ADMIN_IDS, f"format ishlamadi: {raw}"


@pytest.mark.requires_redis
class TestConcurrencyCounterExpiry:
    """Rad etilgan so'rov hisoblagich muddatini uzaytirmasligi kerak.

    2026-09-09: `acquire_job` muddatni `nx` siz qo'yardi, ya'ni RAD ETILGAN
    so'rov ham uni yana bir soatga surardi. Jarayon ish ustida o'lsa
    hisoblagich osilib qolardi va soatiga bittagina so'rov kelsa ham hech
    qachon tarqamasdi — bot hamma uchun abadiy "band" bo'lib qolardi.
    """

    async def test_rejected_request_does_not_extend_the_global_key(
        self, limit_service: LimitService, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        await settings_service.set("limits.global_concurrent_jobs", 1)
        await limit_service.acquire_job(5_001, is_pro=False)

        # Jarayon o'lgan holatni taqlid qilamiz: muddat qisqartiriladi.
        await redis_client.expire(GLOBAL_CONCURRENT_KEY, 30)
        before = await redis_client.ttl(GLOBAL_CONCURRENT_KEY)

        with pytest.raises(BotBusyError):
            await limit_service.acquire_job(5_002, is_pro=False)

        assert await redis_client.ttl(GLOBAL_CONCURRENT_KEY) <= before

    async def test_rejected_request_does_not_extend_the_user_key(
        self, limit_service: LimitService, settings_service: SettingsService, redis_client: Redis
    ) -> None:
        await settings_service.set("limits.free_concurrent_jobs", 1)
        await limit_service.acquire_job(5_003, is_pro=False)

        key = USER_CONCURRENT_KEY.format(user_id=5_003)
        await redis_client.expire(key, 30)
        before = await redis_client.ttl(key)

        with pytest.raises(ConcurrencyLimitError):
            await limit_service.acquire_job(5_003, is_pro=False)

        assert await redis_client.ttl(key) <= before


class TestLibraryLogsReachTheFile:
    """Kutubxona xatolari log fayliga tushishi kerak.

    2026-09-09: loguru standart `logging` ni ushlamasdi. `logs/bot.log` da
    bitta ERROR ko'rinardi, o'sha davr uchun `journalctl` da esa 57 ta xato
    satri bor edi — ya'ni fayl sog'lom ko'rsatardi. Handler ichidagi
    kutilmagan xatoni aiogram aynan shu yo'l bilan yozadi.
    """

    def test_stdlib_logger_output_is_written(self, tmp_path: Path) -> None:
        log_file = tmp_path / "intercept.log"
        setup_logging("INFO", log_file)
        try:
            try:
                raise ValueError("kutilmagan")
            except ValueError:
                logging.getLogger("aiogram.event").exception("Cause exception while process update")
        finally:
            _close_logs()

        text = log_file.read_text(encoding="utf-8")
        assert "Cause exception while process update" in text
        assert "ValueError: kutilmagan" in text


@pytest.mark.e2e
@pytest.mark.requires_redis
class TestUnexpectedErrorReachesTheUser:
    """Kutilmagan xatoda foydalanuvchi javobsiz qolmasligi kerak.

    2026-09-09: `dispatcher.errors` handleri yo'q edi. Handler ichidagi
    kutilmagan xatoni aiogram ushlab, standart `logging` ga yozib,
    yangilanishni tashlab yuborardi — odam esa hech qanday javob olmay
    kutib qolardi.
    """

    @staticmethod
    def _explode(dispatcher: Dispatcher) -> None:
        """Dispatcher'ning o'z kuzatuvchisiga yiqiladigan handler qo'yadi.

        Aynan o'z kuzatuvchisiga: u sub-routerlardan oldin tekshiriladi,
        ya'ni `/portlash` yuklash handleriga tushib ketmaydi.
        """

        async def boom(message: Message) -> None:
            raise RuntimeError("ataylab yiqilish")

        dispatcher.message.register(boom, Command("portlash"))

    async def test_user_gets_an_error_message(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        self._explode(dispatcher)
        tg_id = 5_101

        await dispatcher.feed_update(bot, make_message("/portlash", tg_id=tg_id))

        texts = [str(m.payload.get("text") or "") for m in telegram_state.messages_to(tg_id)]
        assert texts, "foydalanuvchi hech qanday javob olmadi"
        assert "Kutilmagan xatolik" in texts[-1]

    async def test_message_uses_the_saved_language(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """Botda tanlangan til ustun, telefon tili emas.

        2026-09-10 jonli sinovda: botda o'zbekcha tanlagan odam INGLIZCHA
        xato oldi, chunki handler faqat `language_code` ga qarardi.
        """
        self._explode(dispatcher)
        tg_id = 5_103
        await container.users.get_or_create(tg_id, client_language="en")
        await container.users.set_language(tg_id, "uz")

        await dispatcher.feed_update(
            bot, make_message("/portlash", tg_id=tg_id, language_code="en")
        )

        texts = [str(m.payload.get("text") or "") for m in telegram_state.messages_to(tg_id)]
        assert texts
        assert "Kutilmagan xatolik" in texts[-1], f"o'zbekcha emas: {texts[-1]}"

    async def test_polling_is_not_interrupted(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        """Xato handleri `True` qaytaradi — aiogram uni qayta ko'tarmaydi."""
        self._explode(dispatcher)
        assert await dispatcher.feed_update(bot, make_message("/portlash", tg_id=5_102)) is True


@pytest.mark.requires_redis
class TestSettingsServiceTouchesNoGlobalState:
    """Sozlama xizmati jarayonning global holatiga tegmasligi kerak.

    2026-09-09: log darajasini qo'llash `SettingsService` ichida edi. U
    `get_settings()` orqali HAQIQIY `.env` ni o'qir va `setup_logging()` ni
    ishlab chiqarish log fayliga yo'naltirardi. `reset_all()` uni shartsiz
    chaqirgani uchun oddiy test ham jonli faylga yozib qo'yardi — va
    `setup_logging` `logger.remove()` qilgani sababli undan keyingi barcha
    testlarning loglash sozlamasi almashardi.
    """

    async def test_reset_all_does_not_reconfigure_logging(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        marker = tmp_path / "sink.log"
        root = logging.getLogger()
        sink = logging.FileHandler(marker, encoding="utf-8")
        previous_level = root.level
        root.addHandler(sink)
        root.setLevel(logging.INFO)
        try:
            await settings_service.reset_all()
            assert sink in root.handlers, "sink olib tashlangan — loglash qayta sozlangan"
            await settings_service.set("service.log_level", "DEBUG")
            assert sink in root.handlers
            logging.getLogger("test").warning("sink hali tirikmi")
        finally:
            root.removeHandler(sink)
            root.setLevel(previous_level)
            sink.close()

        assert "sink hali tirikmi" in marker.read_text(encoding="utf-8")


@pytest.mark.e2e
@pytest.mark.requires_redis
class TestSettingEditHasAnExit:
    """Qiymat kiritish ekranidan chiqish yo'li bo'lishi kerak.

    2026-09-10, jonli sinovda topildi: `adm:edit:` bosilgach xabar
    TUGMASIZ qolardi va FSM holati Redis'da saqlanardi. Admin qiymat
    kiritmasa, keyingi har qanday xabari — oddiy yuklash havolasi ham —
    sozlama qiymati deb qabul qilinardi. Holat botni qayta ishga
    tushirgandan keyin ham yo'qolmasdi.
    """

    KEY = "limits.free_daily_downloads"

    async def test_prompt_offers_a_cancel_button(
        self, dispatcher: Dispatcher, bot: Bot, telegram_state: TelegramState
    ) -> None:
        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        await dispatcher.feed_update(
            bot, make_callback(f"adm:edit:{self.KEY}", tg_id=BOOTSTRAP_ADMIN_ID)
        )

        last = telegram_state.messages_to(BOOTSTRAP_ADMIN_ID)[-1]
        markup = last.payload.get("reply_markup")
        assert markup, "qiymat so'ralgan ekranda umuman tugma yo'q"
        data = json.loads(markup) if isinstance(markup, str) else markup
        targets = [b.get("callback_data") for row in data["inline_keyboard"] for b in row]
        assert f"adm:key:{self.KEY}" in targets, f"bekor qilish tugmasi yo'q: {targets}"

    async def test_a_command_leaves_the_state(
        self, dispatcher: Dispatcher, bot: Bot, container: Container, telegram_state: TelegramState
    ) -> None:
        """`/start` sozlama qiymatiga aylanmasligi kerak."""
        before = await container.settings.get_int(self.KEY)

        await dispatcher.feed_update(bot, make_message("/admin", tg_id=BOOTSTRAP_ADMIN_ID))
        await dispatcher.feed_update(
            bot, make_callback(f"adm:edit:{self.KEY}", tg_id=BOOTSTRAP_ADMIN_ID)
        )
        await dispatcher.feed_update(bot, make_message("/start", tg_id=BOOTSTRAP_ADMIN_ID))

        assert await container.settings.get_int(self.KEY) == before
        # Holat tozalangani: keyingi oddiy matn yana qiymat sifatida
        # qabul qilinmasligi kerak.
        await dispatcher.feed_update(bot, make_message("777", tg_id=BOOTSTRAP_ADMIN_ID))
        assert await container.settings.get_int(self.KEY) == before


@pytest.mark.requires_redis
class TestDailyLimitClosesTheRecord:
    """Limitga urilgan so'rov bazada `running` bo'lib qolmasligi kerak.

    2026-09-10 jonli sinovda topildi: gate va sifat tanlash so'rovni
    to'xtatib turadi, shu orada kunlik hisoblagich to'ladi. Fayl to'liq
    yuklab olingan, keyin `consume_daily` xato bergan va `_record_finish`
    umuman chaqirilmagan — yozuv na `done`, na `failed` bo'lib qolgan va
    admin statistikasida ko'rinmagan.
    """

    async def test_record_is_marked_failed(
        self,
        download_service: DownloadService,
        settings_service: SettingsService,
        session_factory: async_sessionmaker[AsyncSession],
        container: Container,
    ) -> None:
        await settings_service.set("limits.free_daily_downloads", 1)
        user = await container.users.get_or_create(5_201)
        parsed = parse("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        await container.cache.store(
            platform="youtube", media_id=parsed.media_id, quality="360p", file_id="CACHED"
        )

        # Birinchisi limitni to'ldiradi, ikkinchisi unga uriladi.
        await download_service.execute(
            user_db_id=user.id, tg_id=5_201, parsed=parsed, quality="360p", is_pro=False
        )
        with pytest.raises(DailyLimitReachedError):
            await download_service.execute(
                user_db_id=user.id, tg_id=5_201, parsed=parsed, quality="360p", is_pro=False
            )

        async with session_factory() as session:
            statuses = list(
                (await session.execute(select(Download.status).where(Download.user_id == user.id)))
                .scalars()
                .all()
            )
        assert "running" not in statuses, f"yozuv `running` bo'lib qoldi: {statuses}"
        assert statuses.count("failed") == 1, f"limit yozuvi `failed` emas: {statuses}"
