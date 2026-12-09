"""Tez testlar tashqi tarmoqqa chiqa olmasligini tekshiradi.

Qo'riqchining o'zi ishlamasa, u faqat qog'ozda qoladi — shuning uchun bu yerda
haqiqatan tashqariga chiqishga urinib ko'riladi.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


class TestOutboundIsBlocked:
    def test_proxy_variables_are_set(self) -> None:
        assert os.environ.get("HTTPS_PROXY") == "http://127.0.0.1:1"
        assert os.environ.get("HTTP_PROXY") == "http://127.0.0.1:1"

    def test_localhost_is_exempt(self) -> None:
        """Redis, MySQL va soxta Telegram serveri chetlab o'tilishi shart."""
        no_proxy = os.environ.get("NO_PROXY", "")
        assert "127.0.0.1" in no_proxy
        assert "localhost" in no_proxy

    def test_real_request_fails_fast(self) -> None:
        """Tashqi manzilga so'rov sekin emas, darhol yiqilishi kerak."""
        import urllib.error
        import urllib.request

        started = time.perf_counter()
        with pytest.raises((urllib.error.URLError, OSError)):
            urllib.request.urlopen("https://www.youtube.com/", timeout=10)
        assert time.perf_counter() - started < 5, "tarmoq bloklanmadi, kutish uzoq"

    async def test_extractor_probe_cannot_reach_youtube(self, tmp_path: Path) -> None:
        """Ekstraktor ham chiqa olmasligi kerak — asosiy xavf shu yerda."""
        from app.modules.download.infrastructure.extractor import Extractor
        from app.modules.settings.infrastructure.service import SettingsService
        from app.shared.core.db import create_all, make_engine, make_session_factory
        from app.shared.core.errors import TezSaverError

        engine = make_engine("sqlite+aiosqlite:///:memory:")
        await create_all(engine)
        extractor = Extractor(SettingsService(make_session_factory(engine)), tmp_path)
        try:
            with pytest.raises(TezSaverError):
                await extractor.probe(
                    "https://www.youtube.com/watch?v=dQw4w9WgXcQ", platform="youtube"
                )
        finally:
            await engine.dispose()
