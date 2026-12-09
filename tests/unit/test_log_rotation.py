"""Rotation, compression and age-based retention of the log files."""

from __future__ import annotations

import gzip
import logging
import os
import time
import zipfile
from pathlib import Path

import pytest

from app.shared.config.log_rotation import CompressingRotatingFileHandler


def _record(text: str) -> logging.LogRecord:
    return logging.LogRecord("t", logging.INFO, __file__, 1, text, None, None)


def _read(path: Path) -> str:
    if path.suffix == ".gz":
        return gzip.decompress(path.read_bytes()).decode()
    with zipfile.ZipFile(path) as archive:
        return archive.read(archive.namelist()[0]).decode()


@pytest.mark.parametrize("compression", ["zip", "gz"])
def test_rotates_by_size_and_loses_nothing(tmp_path: Path, compression: str) -> None:
    handler = CompressingRotatingFileHandler(
        tmp_path / "bot.log", max_bytes=200, retention_seconds=3600, compression=compression
    )
    for i in range(30):
        handler.emit(_record(f"line-{i:03d} " + "x" * 30))
    handler.close()
    archives = sorted(tmp_path.glob(f"bot.*.log.{compression}"))
    assert len(archives) > 3
    everything = "".join(_read(a) for a in archives) + (tmp_path / "bot.log").read_text()
    assert sorted(line.split()[0] for line in everything.splitlines()) == [
        f"line-{i:03d}" for i in range(30)
    ]
    assert (tmp_path / "bot.log").stat().st_size <= 200


def test_a_repeating_clock_never_overwrites_an_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import datetime

    from app.shared.config import log_rotation

    class FrozenClock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> FrozenClock:
            return cls(2026, 1, 1, 12, 0, 0, 0)

    monkeypatch.setattr(log_rotation, "datetime", FrozenClock)
    handler = CompressingRotatingFileHandler(
        tmp_path / "bot.log", max_bytes=1, retention_seconds=None
    )
    for i in range(5):
        handler.emit(_record(f"line-{i}"))
    handler.close()
    archived = sorted(_read(a).strip() for a in tmp_path.glob("bot.*.zip"))
    assert archived == [f"line-{i}" for i in range(4)]


def test_one_oversized_record_does_not_loop(tmp_path: Path) -> None:
    handler = CompressingRotatingFileHandler(
        tmp_path / "bot.log", max_bytes=10, retention_seconds=3600
    )
    handler.emit(_record("y" * 100))
    handler.close()
    assert "y" * 100 in (tmp_path / "bot.log").read_text()
    assert not list(tmp_path.glob("bot.*.zip"))


def test_retention_is_by_age_and_only_for_matching_files(tmp_path: Path) -> None:
    old = time.time() - 10 * 86400
    stale = [
        tmp_path / "bot_2026-11-01.log",
        tmp_path / "bot_2026-11-01.2026-11-01_10-00-00_1.log.zip",
    ]
    kept = [tmp_path / "bot_json_2026-11-01.log", tmp_path / "unrelated.txt"]
    fresh = tmp_path / "bot_2026-11-28.log"
    for path in [*stale, *kept, fresh]:
        path.write_text("data")
    for path in [*stale, *kept]:
        os.utime(path, (old, old))
    handler = CompressingRotatingFileHandler(
        tmp_path / "bot_2026-11-29.log",
        max_bytes=None,
        retention_seconds=7 * 86400,
        prune_pattern=r"bot_\d{4}-\d{2}-\d{2}\..*",
    )
    handler.emit(_record("now"))
    handler.close()
    assert not any(p.exists() for p in stale)
    assert all(p.exists() for p in [*kept, fresh, tmp_path / "bot_2026-11-29.log"])


def test_unknown_compression_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        CompressingRotatingFileHandler(
            tmp_path / "a.log", max_bytes=1, retention_seconds=1, compression="bz2"
        )
