"""Testlar uchun umumiy fixture'lar."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

import pytest

from app.shared.config.settings import BootstrapSettings, get_settings

# Testlar ishlab chiquvchining haqiqiy `.env` fayliga yoki qobiq (shell)
# o'zgaruvchilariga bog'liq bo'lmasligi kerak.
_ENV_PREFIXES = (
    "BOT_",
    "APP_ENV",
    "BOOTSTRAP_ADMIN_IDS",
    "DB_",
    "REDIS_URL",
    "DATA_DIR",
    "LOG_",
)


def subprocess_env(*, project_root: Path, **extra: str) -> dict[str, str]:
    """`.env` ta'sirisiz alohida jarayon uchun minimal muhit.

    Import xavfsizligi testlari Python'ni butunlay tozalangan muhitda
    chaqiradi — maqsad `.env` yo'qligida ham modul ko'tarilishini isbotlash.

    `LD_LIBRARY_PATH` bitta istisno bo'lib saqlanadi. CI self-hosted
    runner'da `actions/setup-python` ko'chma interpretator beradi va u
    `libpython3.x.so` ni aynan shu yo'ldan topadi; tushib qolsa jarayon
    hatto boshlanmasdan `error while loading shared libraries` bilan 127
    qaytaradi. Bu yuklovchi yo'li, ilova sozlamasi emas — testning
    maqsadiga daxli yo'q.
    """
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(project_root)}
    library_path = os.environ.get("LD_LIBRARY_PATH")
    if library_path:
        env["LD_LIBRARY_PATH"] = library_path
    env.update(extra)

    return env


class SettingsFactory(Protocol):
    """`make_settings` fixture'ining chaqiruv imzosi."""

    def __call__(self, **overrides: Any) -> BootstrapSettings: ...


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Har bir testdan oldin loyihaga tegishli muhit o'zgaruvchilarini tozalaydi."""
    for key in list(os.environ):
        if key.startswith(_ENV_PREFIXES):
            monkeypatch.delenv(key, raising=False)

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_outbound_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """`network` belgisi yo'q testlar tashqi tarmoqqa chiqa olmasin.

    Bugun uch marta shu bo'ldi: test kodning yiqilishiga tayanib yozilgan,
    keyin kod tuzatilgan va o'sha test chinakam Instagram'dan video yuklab
    ola boshlagan — sekin va tashqi platformaga bog'liq.

    Bu mock emas: yt-dlp'ga haqiqiy, lekin hech kim tinglamaydigan proxy
    beriladi va so'rov darhol yiqiladi. `localhost` chetlab o'tiladi, ya'ni
    Redis, MySQL va soxta Telegram serveri ta'sirlanmaydi.
    """
    if request.node.get_closest_marker("network") or request.node.get_closest_marker("instagram"):
        return
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1,::1")


@pytest.fixture
def make_settings(tmp_path: Path) -> SettingsFactory:
    """`BootstrapSettings` obyektini vaqtinchalik papkalar bilan quradi.

    `_env_file=None` haqiqiy `.env` faylini o'qishni o'chiradi, shuning uchun
    testlar mashinadan mashinaga bir xil natija beradi.
    """

    def _factory(**overrides: Any) -> BootstrapSettings:
        defaults: dict[str, Any] = {
            "BOT_TOKEN": "123456:TEST-TOKEN",
            "DATA_DIR": tmp_path / "data",
            "LOG_FILE_PATH": tmp_path / "logs" / "bot.log",
        }
        defaults.update(overrides)
        return BootstrapSettings(_env_file=None, **defaults)

    return _factory


# ---------------------------------------------------------------------------
# Haqiqiy infratuzilma fixture'lari.
#
# Loyiha talabi: testlarda mock/stub ishlatilmaydi. Shu sababli bu yerda
# haqiqiy SQLite fayl bazasi va haqiqiy Redis serveri ishlatiladi.
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402
import contextlib  # noqa: E402
import fcntl  # noqa: E402
import tempfile  # noqa: E402
from collections.abc import AsyncIterator, Awaitable, Callable  # noqa: E402

from redis.asyncio import Redis  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker  # noqa: E402

from app.modules.broadcast.infrastructure.broadcast_service import BroadcastService  # noqa: E402
from app.modules.download.infrastructure.cache_service import CacheService  # noqa: E402
from app.modules.limits.infrastructure.service import LimitService  # noqa: E402
from app.modules.settings.infrastructure.service import SettingsService  # noqa: E402
from app.shared.core.db import create_all, drop_all, make_engine, make_session_factory  # noqa: E402
from app.shared.core.redis import make_redis, ping  # noqa: E402

#: Testlar uchun Redis manzili. CI'da `TEST_REDIS_URL` orqali almashtiriladi.
_BASE_REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:6399/15")


def _worker_redis_url() -> str:
    """Har bir `pytest-xdist` ishchisiga alohida Redis bazasi.

    Redis fixture'i har testdan oldin `flushdb` qiladi. Parallel ishlaganda
    ishchilar bitta bazani bo'lishsa, biri ikkinchisining ma'lumotini
    o'chirib yuborardi — va bu tasodifiy, takrorlanmaydigan yiqilishlarga
    olib kelardi.

    Redis'da sukut bo'yicha 16 ta baza bor (0-15), ishchilar esa 15 dan
    pastga qarab taqsimlanadi. Undan ko'p ishchi so'ralsa **xato beriladi**:
    umumiy bazaga qaytish testlarni jimgina buzardi — o'lchandi, 24 ishchi
    bilan 11 ta test tasodifiy yiqildi. Aniq xabar bunday holatda ancha
    foydaliroq.
    """
    worker = os.getenv("PYTEST_XDIST_WORKER", "")
    if not worker.startswith("gw"):
        return _BASE_REDIS_URL
    index = int(worker.removeprefix("gw") or 0)
    base, _, current = _BASE_REDIS_URL.rpartition("/")
    if not current.isdigit():
        return _BASE_REDIS_URL
    db = int(current) - index
    if db < 0:
        raise RuntimeError(
            f"pytest-xdist ishchisi {worker} uchun alohida Redis bazasi yo'q "
            f"(mavjud: {int(current) + 1} ta). Ishchilar sonini kamaytiring: "
            f"pytest -n {int(current) + 1}"
        )
    return f"{base}/{db}"


TEST_REDIS_URL = _worker_redis_url()


@pytest.fixture(scope="session", autouse=True)
def _own_the_redis_database() -> Iterator[None]:
    """Bitta Redis bazasiga bir vaqtda faqat bitta jarayon tegsin.

    `_worker_redis_url` bitta sessiya ICHIDAGI ishchilarni ajratadi, lekin
    sessiyalar orasida emas: ikkinchi sessiyaning `gw0..gw3` ishchilari
    xuddi o'sha 15..12 bazalariga tushadi va bir-birining ma'lumotini
    `flushdb` bilan o'chiradi.

    2026-09-10 da o'lchandi: ikkita sessiya ataylab bir vaqtda ishga
    tushirilganda Redis testlari yiqildi (`assert 9 == 5` — hisoblagich
    ikkita sessiyadan oshgan). `pre-push` hook'i ham shu sababdan 445 ta
    setup xatosi berib push'ni to'xtatgan edi: dasturchi pytest'ni
    endigina tugatib, darhol push qilgan.

    Qulf BAZA bo'yicha olinadi, sessiya bo'yicha emas. Sessiyani aniqlashga
    urinish keraksiz murakkablik edi va teshik qoldirardi: bu yerda ishchi
    o'z bazasini qulflaydi, xolos. Bitta sessiyaning ishchilari turli
    bazalarda, ya'ni ular bir-birini kutmaydi; boshqa sessiyaning o'sha
    bazani so'ragan ishchisi esa kutadi.

    Kutish — soxta yiqilishdan yaxshi: soxta yiqilish tuzatilishi kerak
    bo'lgan narsaga o'xshab ko'rinadi va vaqtni yeydi.
    """
    database = TEST_REDIS_URL.rpartition("/")[2]
    lock_path = Path(tempfile.gettempdir()) / f"tezsaver-pytest-redis-{database}.lock"
    with lock_path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _test_db_url(tmp_path: Path, name: str = "test.db") -> str:
    """`DATABASE_URL` (db-matrix: PostgreSQL, MySQL, SQLite) yoki sukut SQLite fayli.

    Ulangan server bitta baza bo'lib qoladi: testlar uni ketma-ket ishlatadi
    (`pytest -q`, `-n` yo'q), har testdan oldin va keyin jadvallar tozalanadi.
    """
    return os.environ.get("DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / name}"


@pytest.fixture
async def db_engine(tmp_path: Path) -> AsyncIterator[AsyncEngine]:
    """Har bir test uchun toza baza (`DATABASE_URL` yoki SQLite fayli)."""
    engine = make_engine(_test_db_url(tmp_path))
    await drop_all(engine)
    await create_all(engine)
    try:
        yield engine
    finally:
        await drop_all(engine)
        await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessiya fabrikasi."""
    return make_session_factory(db_engine)


@pytest.fixture
async def redis_client() -> AsyncIterator[Redis]:
    """Haqiqiy Redis. Server yo'q bo'lsa test o'tkazib yuboriladi (soxta emas)."""
    client = make_redis(TEST_REDIS_URL)
    if not await ping(client):
        await client.aclose()
        pytest.skip(f"Redis mavjud emas: {TEST_REDIS_URL}")
    await client.flushdb()
    try:
        yield client
    finally:
        with contextlib.suppress(Exception):
            await client.flushdb()
        await client.aclose()


@pytest.fixture
async def settings_service(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[SettingsService]:
    """Redis'siz sozlamalar xizmati (bitta jarayon uchun yetarli)."""
    service = SettingsService(session_factory)
    yield service


@pytest.fixture
async def settings_service_with_redis(
    session_factory: async_sessionmaker[AsyncSession],
    redis_client: Redis,
) -> AsyncIterator[SettingsService]:
    """Redis pub/sub invalidatsiyasi yoqilgan sozlamalar xizmati."""
    service = SettingsService(session_factory, redis_client)
    await service.start_listener()
    try:
        yield service
    finally:
        await service.stop_listener()


@pytest.fixture
def anyio_backend() -> str:
    """`asyncio` backend (aiogram va SQLAlchemy shu bilan ishlaydi)."""
    return "asyncio"


ConditionFn = Callable[[], bool | Awaitable[bool]]


async def wait_for(
    condition: ConditionFn,
    *,
    limit: float = 2.0,
    interval: float = 0.02,
) -> bool:
    """Shart bajarilishini kutadi. Chaos va recovery testlarida ishlatiladi.

    Args:
        condition: har chaqiruvda `bool` qaytaruvchi (sinxron yoki async) funksiya.
        limit: maksimal kutish vaqti (soniya).
        interval: tekshiruvlar orasidagi interval.

    Returns:
        Shart bajarilgan bo'lsa `True`, vaqt tugasa `False`.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + limit
    while loop.time() < deadline:
        outcome = condition()
        result = await outcome if isinstance(outcome, Awaitable) else outcome
        if result:
            return True
        await asyncio.sleep(interval)
    return False


@pytest.fixture
async def limit_service(
    redis_client: Redis,
    settings_service: SettingsService,
) -> LimitService:
    """Haqiqiy Redis va haqiqiy sozlamalar bilan limit xizmati."""
    from app.modules.limits.infrastructure.service import LimitService

    return LimitService(redis_client, settings_service)


@pytest.fixture
async def cache_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
    redis_client: Redis,
) -> CacheService:
    """Haqiqiy baza va Redis bilan kesh xizmati."""
    return CacheService(session_factory, settings_service, redis_client)


# ---------------------------------------------------------------------------
# Haqiqiy Telegram Bot API serveri.
#
# `tests/support/telegram_server.py` — aiohttp asosidagi haqiqiy HTTP server.
# aiogram unga haqiqiy so'rov yuboradi, shuning uchun serializatsiya, xatolik
# ishlovi va tarmoq qatlami ham sinovdan o'tadi.
# ---------------------------------------------------------------------------

from aiogram import Bot  # noqa: E402
from aiogram.client.telegram import TelegramAPIServer  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402

from app.modules.download.infrastructure.download_service import DownloadService  # noqa: E402
from app.modules.payments.infrastructure.payment_service import PaymentService  # noqa: E402
from app.modules.sponsors.infrastructure.gate_service import GateService  # noqa: E402
from app.modules.sponsors.infrastructure.sponsor_service import SponsorService  # noqa: E402
from app.modules.sponsors.infrastructure.telegram_membership import BotMembershipChecker  # noqa: E402
from app.modules.users.infrastructure.service import UserService  # noqa: E402
from tests.support.telegram_server import FastClosingSession, TelegramState, build_app  # noqa: E402

TEST_BOT_TOKEN = "424242:TEST-BOT-TOKEN"


@pytest.fixture
def telegram_state() -> TelegramState:
    """Test serverining xotiradagi holati."""
    return TelegramState()


@pytest.fixture
async def telegram_server(telegram_state: TelegramState) -> AsyncIterator[TestServer]:
    """Ishga tushirilgan haqiqiy Bot API serveri."""
    server = TestServer(build_app(telegram_state))
    await server.start_server()
    try:
        yield server
    finally:
        await server.close()


@pytest.fixture
async def bot(telegram_server: TestServer) -> AsyncIterator[Bot]:
    """Lokal serverga yo'naltirilgan haqiqiy aiogram `Bot`."""
    base = f"http://{telegram_server.host}:{telegram_server.port}/bot{{token}}/{{method}}"
    file_url = f"http://{telegram_server.host}:{telegram_server.port}/file/bot{{token}}/{{path}}"
    session = FastClosingSession(api=TelegramAPIServer(base=base, file=file_url))
    instance = Bot(token=TEST_BOT_TOKEN, session=session)
    try:
        yield instance
    finally:
        await instance.session.close()


@pytest.fixture
def membership_checker(bot: Bot) -> BotMembershipChecker:
    """Haqiqiy Bot orqali ishlaydigan a'zolik tekshiruvchisi."""
    return BotMembershipChecker(bot)


@pytest.fixture
async def gate_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
    redis_client: Redis,
    membership_checker: BotMembershipChecker,
) -> GateService:
    """Haqiqiy baza, Redis va Bot API bilan gate xizmati."""
    return GateService(session_factory, settings_service, redis_client, membership_checker)


@pytest.fixture
async def sample_video(tmp_path: Path) -> Path:
    """Haqiqiy ffmpeg bilan yaratilgan haqiqiy 10 soniyalik video.

    Soxta fayl emas: h264 bilan kodlangan, ffprobe o'qiy oladigan to'liq mp4.
    """
    from app.modules.download.infrastructure.media_tools import ffmpeg_path

    binary = ffmpeg_path()
    if binary is None:
        pytest.skip("ffmpeg o'rnatilmagan")

    target = tmp_path / "sample.mp4"
    process = await asyncio.create_subprocess_exec(
        binary,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=10:size=320x240:rate=15",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=10",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(target),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    if process.returncode != 0 or not target.exists():
        pytest.skip(f"sinov videosini yaratib bo'lmadi: {stderr.decode()[:200]}")
    return target


@pytest.fixture
async def user_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
) -> UserService:
    """Foydalanuvchi xizmati."""
    return UserService(session_factory, settings_service)


@pytest.fixture
async def download_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
    limit_service: LimitService,
    gate_service: GateService,
    cache_service: CacheService,
    tmp_path: Path,
) -> DownloadService:
    """To'liq bog'langan yuklash orkestratori."""
    from app.modules.download.infrastructure.extractor import Extractor

    return DownloadService(
        session_factory=session_factory,
        settings=settings_service,
        limits=limit_service,
        gate=gate_service,
        cache=cache_service,
        extractor=Extractor(settings_service, tmp_path / "downloads"),
    )


# ---------------------------------------------------------------------------
# To'liq ilova (E2E uchun).
# ---------------------------------------------------------------------------

from aiogram import Dispatcher  # noqa: E402
from aiogram.fsm.storage.memory import MemoryStorage  # noqa: E402

from app.infrastructure.container import Container, build_container  # noqa: E402
from app.main import build_dispatcher  # noqa: E402

BOOTSTRAP_ADMIN_ID = 900_001


@pytest.fixture
def bootstrap_settings(tmp_path: Path) -> BootstrapSettings:
    """Test uchun bootstrap sozlamalari.

    `DB_URL` va `REDIS_URL` ataylab ko'rsatiladi: sukut qiymatlari ishlab
    chiqarish MySQL'i va `localhost:6379` ga ishora qiladi. Shu URL orqali
    ulanadigan test dasturchining haqiqiy bazasiga yoki bu mashinada 6379 da
    turgan butunlay begona loyihaning Redis'iga yozib ketardi.
    """
    return BootstrapSettings(
        _env_file=None,
        BOT_TOKEN=TEST_BOT_TOKEN,
        BOT_USERNAME="TezSaverTestBot",
        BOOTSTRAP_ADMIN_IDS=[BOOTSTRAP_ADMIN_ID],
        DB_URL=_test_db_url(tmp_path, "bootstrap.db"),
        DB_SYNC_URL=f"sqlite:///{tmp_path / 'bootstrap.db'}",
        REDIS_URL=TEST_REDIS_URL,
        DATA_DIR=tmp_path / "data",
        LOG_FILE_PATH=tmp_path / "logs" / "bot.log",
    )


@pytest.fixture
async def container(
    bootstrap_settings: BootstrapSettings,
    bot: Bot,
    db_engine: AsyncEngine,
    redis_client: Redis,
    tmp_path: Path,
) -> AsyncIterator[Container]:
    """Haqiqiy baza, Redis va Bot bilan to'liq konteyner."""
    instance = build_container(
        bootstrap_settings,
        bot,
        engine=db_engine,
        redis=redis_client,
        download_dir=tmp_path / "downloads",
    )
    yield instance


@pytest.fixture
async def dispatcher(container: Container) -> Dispatcher:
    """Handler'lari ulangan haqiqiy dispatcher."""
    return build_dispatcher(container, storage=MemoryStorage())


@pytest.fixture
async def payment_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
    user_service: UserService,
) -> PaymentService:
    """To'lov xizmati."""
    return PaymentService(session_factory, settings_service, user_service)


@pytest.fixture
async def sponsor_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
) -> SponsorService:
    """Homiy xizmati."""
    return SponsorService(session_factory, settings_service)


@pytest.fixture
async def broadcast_service(
    session_factory: async_sessionmaker[AsyncSession],
    settings_service: SettingsService,
    redis_client: Redis,
) -> BroadcastService:
    """Reklama tarqatish xizmati."""
    return BroadcastService(session_factory, settings_service, redis_client)
