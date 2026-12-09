"""Crash'dan qolgan vaqtinchalik fayllarni supurish.

Haqiqiy fayllar bilan ishlaydi: fayl yaratiladi, `mtime` orqaga suriladi va
supurish natijasi diskdan tekshiriladi.
"""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import Extractor
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = [pytest.mark.integration, pytest.mark.requires_redis]


def _aged_file(directory: Path, name: str, *, hours_old: float) -> Path:
    """Berilgan yoshdagi haqiqiy fayl yaratadi."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(b"yarim yuklangan")
    old = time.time() - hours_old * 3600
    os.utime(path, (old, old))
    return path


@pytest.fixture
def download_dir(tmp_path: Path) -> Path:
    return tmp_path / "downloads"


@pytest.fixture
def extractor(settings_service: SettingsService, download_dir: Path) -> Extractor:
    return Extractor(settings_service, download_dir)


class TestSweep:
    async def test_old_file_is_removed(self, extractor: Extractor, download_dir: Path) -> None:
        stale = _aged_file(download_dir, "abandoned.mp4", hours_old=12)
        assert await extractor.sweep_temp_files() == 1
        assert not stale.exists()

    async def test_fresh_file_is_kept(self, extractor: Extractor, download_dir: Path) -> None:
        """Hozir yuklanayotgan fayl o'chirilmasligi kerak."""
        active = _aged_file(download_dir, "in-progress.mp4", hours_old=0)
        assert await extractor.sweep_temp_files() == 0
        assert active.exists()

    async def test_age_comes_from_settings(
        self, extractor: Extractor, download_dir: Path, settings_service: SettingsService
    ) -> None:
        """Chegara reyestrdan olinadi — kodda qattiq yozilmagan."""
        recent = _aged_file(download_dir, "two-hours.mp4", hours_old=2)

        assert await extractor.sweep_temp_files() == 0, "6 soat sukutda saqlanishi kerak"

        await settings_service.set("limits.temp_file_max_age_hours", 1)
        assert await extractor.sweep_temp_files() == 1
        assert not recent.exists()

    async def test_only_old_ones_go(self, extractor: Extractor, download_dir: Path) -> None:
        old_a = _aged_file(download_dir, "a.mp4", hours_old=24)
        old_b = _aged_file(download_dir, "b.webm", hours_old=7)
        fresh = _aged_file(download_dir, "c.mp4", hours_old=1)

        assert await extractor.sweep_temp_files() == 2
        assert not old_a.exists()
        assert not old_b.exists()
        assert fresh.exists()

    async def test_missing_directory_is_not_an_error(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        extractor = Extractor(settings_service, tmp_path / "hech-qachon-yaratilmagan")
        assert await extractor.sweep_temp_files() == 0

    async def test_empty_directory(self, extractor: Extractor, download_dir: Path) -> None:
        await asyncio.to_thread(download_dir.mkdir, parents=True)
        assert await extractor.sweep_temp_files() == 0

    async def test_subdirectories_are_left_alone(
        self, extractor: Extractor, download_dir: Path
    ) -> None:
        """Papkalarga tegilmaydi — faqat fayllar."""
        nested = download_dir / "kichik-papka"
        await asyncio.to_thread(nested.mkdir, parents=True)
        old = time.time() - 48 * 3600
        await asyncio.to_thread(os.utime, nested, (old, old))

        assert await extractor.sweep_temp_files() == 0
        assert nested.is_dir()

    async def test_unreadable_file_does_not_stop_the_sweep(
        self, extractor: Extractor, download_dir: Path
    ) -> None:
        """Bitta fayl o'chirilmasa ham qolganlari supurilishi kerak."""
        _aged_file(download_dir, "birinchi.mp4", hours_old=48)
        protected_dir = download_dir / "himoyalangan"
        await asyncio.to_thread(protected_dir.mkdir)
        _aged_file(download_dir, "ikkinchi.mp4", hours_old=48)

        assert await extractor.sweep_temp_files() == 2
