"""Instagram: avval anonim, rad etilsa burner cookie bilan (2026-09-11, 17-qaror).

Haqiqiy yt-dlp (generic ekstraktor) va haqiqiy HTTP server: server media
faqat burner cookie'si bilan beradi, cookiesiz esa Instagram'ning anonim
limiti kabi 401 "Please wait a few minutes" (2026-09-11 RAW). Tarmoqqa
chiqilmaydi. Redis ham haqiqiy: hisoblagichlar tekshiriladi.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from redis.asyncio import Redis

from app.core.errors import (
    AuthRequiredError,
    ExtractorError,
    MediaNotFoundError,
    PlatformRateLimitError,
)
from app.services.extractor import Extractor, _avatar_url, _instagram_ies
from app.services.settings_service import SettingsService

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]

#: Netscape formati: host, subdomen, yo'l, secure, muddat, nom, qiymat.
JAR = "# Netscape HTTP Cookie File\n127.0.0.1\tFALSE\t/\tFALSE\t0\tsessionid\t{}\n"


def _hour() -> str:
    return f"{datetime.now(UTC):%Y%m%d%H}"


async def _events(redis: Redis, *names: str) -> dict[str, int]:
    return {n: int(await redis.get(f"ig:{n}:{_hour()}") or 0) for n in names}


class _Gate:
    """Media faqat to'g'ri `sessionid` bilan; cookiesiz — anonim limit."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def clip(self, request: web.Request) -> web.Response:
        session = request.cookies.get("sessionid", "")
        self.seen.append(session)
        if session != "BURNER":
            return web.Response(status=401, reason="Please wait a few minutes before you try again")
        return web.Response(body=b"\0" * 2048, content_type="video/mp4")


@pytest.fixture
async def gate() -> AsyncIterator[tuple[_Gate, TestServer]]:
    state = _Gate()
    app = web.Application()
    app.router.add_get("/clip", state.clip)
    server = TestServer(app)
    await server.start_server()
    try:
        yield state, server
    finally:
        await server.close()


@pytest.fixture
async def extractor(
    settings_service: SettingsService, redis_client: Redis, tmp_path: Path
) -> Extractor:
    # Mahalliy serverga taqlid shart emas — faqat oddiy HTTP.
    await settings_service.set("downloader.impersonate_required", False)
    return Extractor(settings_service, tmp_path / "dl", redis=redis_client)


async def _burner(settings_service: SettingsService, tmp_path: Path, session: str) -> Path:
    jar = tmp_path / "burner.txt"
    jar.write_text(JAR.format(session))
    await settings_service.set("downloader.cookies_file", str(jar))
    return jar


async def _probe(extractor: Extractor, server: TestServer) -> dict[str, object]:
    url = str(server.make_url("/clip"))
    options = await extractor.build_options(platform="instagram", quality="720p", for_probe=True)
    run = partial(extractor._extract_info, url, download=False)
    return await extractor._anonymous_first(run, options, url=url)


class TestAnonymousFirst:
    async def test_a_refusal_is_retried_with_the_burner(
        self,
        extractor: Extractor,
        gate: tuple[_Gate, TestServer],
        settings_service: SettingsService,
        redis_client: Redis,
        tmp_path: Path,
    ) -> None:
        state, server = gate
        jar = await _burner(settings_service, tmp_path, "BURNER")

        raw = await _probe(extractor, server)

        assert raw.get("formats"), "burner bilan media kelmadi"
        assert state.seen[0] == "", "birinchi so'rov anonim bo'lishi kerak"
        assert state.seen[-1] == "BURNER"
        assert await _events(redis_client, "anon_rate_limit", "burner_ok") == {
            "anon_rate_limit": 1,
            "burner_ok": 1,
        }
        # yt-dlp cookie faylini ish oxirida qayta yozadi — nusxani, aslini emas.
        assert jar.read_text() == JAR.format("BURNER")
        assert not list((tmp_path / "dl").glob(".cookies-*")), "burner sessiyasi diskda qoldi"

    async def test_without_a_burner_the_refusal_stands(
        self, extractor: Extractor, gate: tuple[_Gate, TestServer], redis_client: Redis
    ) -> None:
        state, server = gate
        with pytest.raises(PlatformRateLimitError):
            await _probe(extractor, server)
        assert set(state.seen) == {""}
        assert await _events(redis_client, "anon_rate_limit") == {"anon_rate_limit": 1}

    async def test_a_refused_burner_is_counted(
        self,
        extractor: Extractor,
        gate: tuple[_Gate, TestServer],
        settings_service: SettingsService,
        redis_client: Redis,
        tmp_path: Path,
    ) -> None:
        """Eskirgan sessiya — `health.sh` shu hisoblagichdan ogohlantiradi."""
        state, server = gate
        await _burner(settings_service, tmp_path, "ESKIRGAN")

        with pytest.raises(PlatformRateLimitError):
            await _probe(extractor, server)

        assert "ESKIRGAN" in state.seen
        assert await _events(redis_client, "burner_refused", "burner_ok") == {
            "burner_refused": 1,
            "burner_ok": 0,
        }

    async def test_other_errors_do_not_touch_the_burner(
        self,
        extractor: Extractor,
        settings_service: SettingsService,
        tmp_path: Path,
    ) -> None:
        """Tarmoq xatosi burner'ni yoqib yubormasligi kerak."""
        await _burner(settings_service, tmp_path, "BURNER")
        jars: list[object] = []

        def broken(options: dict[str, object]) -> dict[str, object]:
            jars.append(options.get("cookiefile"))
            raise ExtractorError("Connection reset by peer")

        with pytest.raises(ExtractorError):
            await extractor._anonymous_first(broken, {}, url="https://www.instagram.com/p/x/")
        assert jars == [None]


@pytest.fixture
async def profile_api() -> AsyncIterator[TestServer]:
    """`web_profile_info` javoblari — 2026-09-11 RAW shakllari."""

    async def info(request: web.Request) -> web.Response:
        match request.query.get("username"):
            case "bor":
                user = {"profile_pic_url_hd": "https://cdn.example/hd.jpg", "full_name": "Bor"}
                return web.json_response({"data": {"user": user}, "status": "ok"})
            case "limit":
                body = {
                    "message": "Please wait a few minutes before you try again.",
                    "require_login": True,
                    "status": "fail",
                }
                return web.json_response(body, status=401)
            case "yopiq":
                return web.json_response(
                    {"message": "login_required", "status": "fail"}, status=403
                )
            case _:
                return web.json_response({"status": "fail"}, status=404)

    app = web.Application()
    app.router.add_get("/info", info)
    server = TestServer(app)
    await server.start_server()
    try:
        yield server
    finally:
        await server.close()


class TestProfileApi:
    async def test_the_profile_is_read(self, profile_api: TestServer) -> None:
        url = str(profile_api.make_url("/info").with_query(username="bor"))
        payload = await asyncio.to_thread(Extractor._fetch_json, url, {"quiet": True})
        assert _avatar_url(payload["data"]["user"]) == "https://cdn.example/hd.jpg"

    @pytest.mark.parametrize(
        ("username", "error"),
        [
            ("limit", PlatformRateLimitError),
            ("yopiq", AuthRequiredError),
            ("yoq", MediaNotFoundError),
        ],
    )
    async def test_the_status_becomes_the_right_error(
        self, profile_api: TestServer, username: str, error: type[Exception]
    ) -> None:
        """Uchalasi ham burner'ga o'tkazadi; faqat to'g'ri xabar bilan."""
        url = str(profile_api.make_url("/info").with_query(username=username))
        with pytest.raises(error):
            await asyncio.to_thread(Extractor._fetch_json, url, {"quiet": True})


class TestAvatarUrl:
    def test_hd_is_preferred(self) -> None:
        user = {"profile_pic_url": "https://cdn/s.jpg", "profile_pic_url_hd": "https://cdn/hd.jpg"}
        assert _avatar_url(user) == "https://cdn/hd.jpg"

    def test_falls_back_to_the_small_one(self) -> None:
        assert _avatar_url({"profile_pic_url": "https://cdn/s.jpg"}) == "https://cdn/s.jpg"

    def test_only_https_is_taken(self) -> None:
        """Manzil javobdan keladi — `file://` mahalliy faylni o'qitardi."""
        assert _avatar_url({"profile_pic_url_hd": "file:///etc/passwd"}) is None
        assert _avatar_url(None) is None


class TestPatchedExtractors:
    def test_stories_keep_their_key(self) -> None:
        from yt_dlp.extractor.instagram import InstagramIE, InstagramStoryIE

        post, story = _instagram_ies()
        assert issubclass(post, InstagramIE) and post.ie_key() == "Instagram"
        assert issubclass(story, InstagramStoryIE) and story.ie_key() == "InstagramStory"
