"""Size-based rotation with compression and age-based retention for stdlib logging.

``logging.handlers.RotatingFileHandler`` keeps a fixed number of backups; this handler keeps
every rotated file until it is older than the retention period.
"""

from __future__ import annotations

import gzip
import logging
import re
import shutil
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path


class CompressingRotatingFileHandler(logging.FileHandler):
    """Write to ``path``; past ``max_bytes`` move the file aside, compress it and prune old ones."""

    def __init__(
        self,
        path: str | Path,
        *,
        max_bytes: int | None,
        retention_seconds: float | None,
        compression: str = "zip",
        encoding: str = "utf-8",
        prune_pattern: str | None = None,
    ) -> None:
        if compression not in ("zip", "gz"):
            raise ValueError(f"unsupported compression: {compression}")
        self.max_bytes = max_bytes
        self.retention_seconds = retention_seconds
        self.compression = compression
        # by default only files rotated from this one; a pattern also covers earlier dated files
        self.prune_pattern = re.compile(prune_pattern or re.escape(f"{Path(path).stem}.") + ".*")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        super().__init__(path, mode="a", encoding=encoding)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if self._should_rotate(record):
                self.rotate()
        except OSError as exc:  # a failed rotation must not lose the record or stop the app
            sys.stderr.write(f"log rotation failed: {exc}\n")
        super().emit(record)

    def _should_rotate(self, record: logging.LogRecord) -> bool:
        if not self.max_bytes:
            return False
        if self.stream is None:
            self.stream = self._open()
        size = self.stream.tell()
        return size > 0 and size + len(f"{self.format(record)}\n".encode()) > self.max_bytes

    def rotate(self) -> None:
        if self.stream is not None:
            self.stream.close()
            self.stream = None
        source = Path(self.baseFilename)
        try:
            if source.exists():
                aside = self._free_name(source)
                source.rename(aside)
                self._compress(aside)
                self.prune()
        finally:
            self.stream = self._open()

    def _free_name(self, source: Path) -> Path:
        """A rotated name that neither it nor its archive uses yet: the clock can repeat."""
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
        number = 0
        while True:
            extra = f"_{number}" if number else ""
            candidate = source.with_name(f"{source.stem}.{stamp}{extra}{source.suffix}")
            if not candidate.exists() and not Path(f"{candidate}.{self.compression}").exists():
                return candidate
            number += 1

    def _compress(self, path: Path) -> None:
        if self.compression == "gz":
            with path.open("rb") as raw, gzip.open(f"{path}.gz", "wb") as packed:
                shutil.copyfileobj(raw, packed)
        else:
            with zipfile.ZipFile(f"{path}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(path, path.name)
        path.unlink()

    def prune(self) -> None:
        """Delete rotated files of this log that are older than the retention period."""
        if self.retention_seconds is None:
            return
        current = Path(self.baseFilename)
        limit = time.time() - self.retention_seconds
        for candidate in current.parent.iterdir():
            if candidate == current or not self.prune_pattern.fullmatch(candidate.name):
                continue
            try:
                if candidate.is_file() and candidate.stat().st_mtime < limit:
                    candidate.unlink()
            except OSError as exc:
                sys.stderr.write(f"log retention failed for {candidate.name}: {exc}\n")

    def close(self) -> None:
        was_open = self.stream is not None
        super().close()
        if was_open:
            self.prune()
