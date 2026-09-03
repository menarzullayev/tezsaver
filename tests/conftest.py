"""Testlar uchun umumiy fixture'lar."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol

import pytest

from app.config.settings import Settings, get_settings

# Testlar ishlab chiquvchining haqiqiy `.env` fayliga yoki qobiq (shell)
# o'zgaruvchilariga bog'liq bo'lmasligi kerak.
_ENV_PREFIXES = (
    "BOT_",
    "APP_ENV",
    "ADMIN_IDS",
    "DATABASE_",
    "DB_",
    "CACHE_DIR",
    "MEDIA_",
    "MAX_FILE_",
    "LOG_",
    "FFMPEG_",
    "PRO_ACCOUNT_",
    "CLICK_",
    "PAYME_",
)


class SettingsFactory(Protocol):
    """`make_settings` fixture'ining chaqiruv imzosi."""

    def __call__(self, **overrides: Any) -> Settings: ...


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Har bir testdan oldin loyihaga tegishli muhit o'zgaruvchilarini tozalaydi."""
    for key in list(os.environ):
        if key.startswith(_ENV_PREFIXES):
            monkeypatch.delenv(key, raising=False)

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def make_settings(tmp_path: Path) -> SettingsFactory:
    """`Settings` obyektini vaqtinchalik papkalar bilan quradi.

    `_env_file=None` haqiqiy `.env` faylini o'qishni o'chiradi, shuning uchun
    testlar mashinadan mashinaga bir xil natija beradi.
    """

    def _factory(**overrides: Any) -> Settings:
        defaults: dict[str, Any] = {
            "BOT_TOKEN": "123456:TEST-TOKEN",
            "CACHE_DIR": tmp_path / "cache",
            "MEDIA_DOWNLOAD_DIR": tmp_path / "downloads",
            "LOG_FILE_PATH": tmp_path / "logs" / "bot.log",
        }
        defaults.update(overrides)
        return Settings(_env_file=None, **defaults)

    return _factory
