"""Karusel yo'l tahlili — yt-dlp javob shaklidan fayllarni ajratish.

Tarmoqqa chiqmaydi: yt-dlp qaytaradigan `raw` lug'at shakli sun'iy quriladi va
`_resolve_paths` / `_entry_meta` uni to'g'ri ajratishini tekshiradi.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.extractor import Extractor

pytestmark = pytest.mark.unit


class TestResolvePaths:
    def test_single_media_from_requested_downloads(self, tmp_path: Path) -> None:
        f = tmp_path / "video.mp4"
        f.touch()
        raw = {"requested_downloads": [{"filepath": str(f)}]}
        assert Extractor._resolve_paths(raw) == [f]

    def test_single_media_from_filename(self, tmp_path: Path) -> None:
        f = tmp_path / "video.mp4"
        raw = {"filename": str(f)}
        assert Extractor._resolve_paths(raw) == [f]

    def test_carousel_returns_all_entries(self, tmp_path: Path) -> None:
        """Karusel: har element o'z faylini beradi — hammasi qaytarilishi kerak."""
        files = [tmp_path / f"item{i}.mp4" for i in range(3)]
        raw = {"entries": [{"requested_downloads": [{"filepath": str(f)}]} for f in files]}
        assert Extractor._resolve_paths(raw) == files

    def test_carousel_with_mixed_photo_and_video(self, tmp_path: Path) -> None:
        img = tmp_path / "1.jpg"
        vid = tmp_path / "2.mp4"
        raw = {
            "entries": [
                {"requested_downloads": [{"filepath": str(img)}]},
                {"requested_downloads": [{"filepath": str(vid)}]},
            ]
        }
        assert Extractor._resolve_paths(raw) == [img, vid]

    def test_empty_entries_falls_back_to_single(self, tmp_path: Path) -> None:
        f = tmp_path / "v.mp4"
        raw = {"entries": [], "filename": str(f)}
        assert Extractor._resolve_paths(raw) == [f]

    def test_no_files_returns_empty(self) -> None:
        assert Extractor._resolve_paths({}) == []

    def test_entry_without_path_is_skipped(self, tmp_path: Path) -> None:
        good = tmp_path / "good.mp4"
        raw = {
            "entries": [
                {"nothing": "here"},
                {"requested_downloads": [{"filepath": str(good)}]},
            ]
        }
        assert Extractor._resolve_paths(raw) == [good]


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
