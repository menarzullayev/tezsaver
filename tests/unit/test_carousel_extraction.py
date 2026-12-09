"""Karusel yo'l tahlili — yt-dlp javob shaklidan fayllarni ajratish.

Tarmoqqa chiqmaydi: yt-dlp qaytaradigan `raw` lug'at shakli sun'iy quriladi va
`_resolve_path` / `_collect` / `_entry_meta` uni to'g'ri ajratishini tekshiradi.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.modules.download.infrastructure.extractor import Extractor
from app.modules.settings.infrastructure.service import SettingsService

pytestmark = [pytest.mark.unit, pytest.mark.integration]


class TestResolvePath:
    """Bitta media: yt-dlp yakuniy yo'lni ikki joyda beradi."""

    def test_single_media_from_requested_downloads(self, tmp_path: Path) -> None:
        f = tmp_path / "video.mp4"
        f.touch()
        raw = {"requested_downloads": [{"filepath": str(f)}]}
        assert Extractor._resolve_path(raw) == f

    def test_single_media_from_filename(self, tmp_path: Path) -> None:
        f = tmp_path / "video.mp4"
        raw = {"filename": str(f)}
        assert Extractor._resolve_path(raw) == f

    def test_no_path_returns_none(self) -> None:
        assert Extractor._resolve_path({}) is None


class TestCollectFiles:
    """Karusel: har element o'z faylini beradi, tartib saqlanadi.

    Ilgari `_resolve_paths` edi. 2026-09-11 da u `_collect` bilan
    almashtirildi: fayl yo'llari alohida yig'ilib metama'lumot indeks
    bo'yicha olinardi — orada faylsiz element bo'lsa hammasi surilardi.
    """

    @staticmethod
    def _video(path: Path) -> dict[str, object]:
        path.write_bytes(b"x")
        return {
            "id": path.stem,
            "formats": [{"format_id": "1"}],
            "requested_downloads": [{"filepath": str(path)}],
        }

    async def test_carousel_returns_all_entries(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        files = [tmp_path / f"item{i}.mp4" for i in range(3)]
        raw = {"entries": [self._video(f) for f in files]}
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="twitter", max_bytes=10_000
        )
        assert [i.path for i in items] == files

    async def test_carousel_with_mixed_photo_and_video(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        img, vid = tmp_path / "1.jpg", tmp_path / "2.mp4"
        raw = {"entries": [self._video(img), self._video(vid)]}
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="twitter", max_bytes=10_000
        )
        assert [i.path for i in items] == [img, vid]
        assert items[0].is_photo and not items[1].is_photo

    async def test_empty_entries_falls_back_to_single(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        f = tmp_path / "v.mp4"
        f.write_bytes(b"x")
        raw = {"entries": [], "formats": [{"format_id": "1"}], "filename": str(f)}
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="twitter", max_bytes=10_000
        )
        assert [i.path for i in items] == [f]

    async def test_no_files_returns_empty(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        items, skipped = await Extractor(settings_service, tmp_path)._collect(
            {}, platform="twitter", max_bytes=10_000
        )
        assert (items, skipped) == ([], False)

    async def test_entry_without_path_is_skipped(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        good = tmp_path / "good.mp4"
        raw = {"entries": [{"nothing": "here"}, self._video(good)]}
        items, _ = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="twitter", max_bytes=10_000
        )
        assert [i.path for i in items] == [good]

    async def test_oversize_entry_is_dropped_and_reported(
        self, settings_service: SettingsService, tmp_path: Path
    ) -> None:
        """Bitta katta element butun karuselni yiqitmaydi, lekin qayd etiladi."""
        big, small = tmp_path / "big.mp4", tmp_path / "small.mp4"
        raw = {"entries": [self._video(big), self._video(small)]}
        big.write_bytes(b"x" * 5000)
        items, skipped = await Extractor(settings_service, tmp_path)._collect(
            raw, platform="twitter", max_bytes=1000
        )
        assert [i.path for i in items] == [small]
        assert skipped is True
        assert not big.exists()


class TestEntryMeta:
    def test_single_returns_whole_raw(self) -> None:
        raw = {"title": "Bitta", "duration": 44}
        assert Extractor._entry_meta(raw) == [raw]

    def test_carousel_returns_per_entry(self) -> None:
        raw = {
            "title": "Albom",
            "entries": [{"title": "1", "duration": 10}, {"title": "2", "duration": 20}],
        }
        meta = Extractor._entry_meta(raw)
        assert len(meta) == 2
        assert meta[0]["title"] == "1"
        assert meta[1]["duration"] == 20

    def test_non_dict_entries_become_empty(self) -> None:
        raw = {"entries": [None, "garbage"]}
        assert Extractor._entry_meta(raw) == [{}, {}]
