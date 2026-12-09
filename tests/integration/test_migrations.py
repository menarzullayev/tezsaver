"""Alembic migratsiyalari.

Eng keng tarqalgan xatolik — model o'zgartirilib, migratsiya yozilmasligi.
Bu testlar shu farqni ushlaydi.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from app.models import Base
from app.shared.config.settings import BASE_DIR
from tests.conftest import subprocess_env

pytestmark = pytest.mark.integration

MIGRATIONS_DIR = BASE_DIR / "migrations" / "versions"


def _alembic(*args: str, db_path: Path) -> subprocess.CompletedProcess[str]:
    """Alembic buyrug'ini vaqtinchalik SQLite bazasi ustida ishga tushiradi."""
    env = subprocess_env(
        project_root=BASE_DIR,
        DB_URL=f"sqlite+aiosqlite:///{db_path}",
        DB_SYNC_URL=f"sqlite:///{db_path}",
        BOT_TOKEN="1:test",
        DATA_DIR=str(db_path.parent / "data"),
        LOG_FILE_PATH=str(db_path.parent / "logs" / "bot.log"),
    )
    return subprocess.run(  # noqa: S603 — sobit argumentlar
        [sys.executable, "-m", "alembic", *args],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


class TestMigrationFiles:
    def test_at_least_one_revision_exists(self) -> None:
        revisions = list(MIGRATIONS_DIR.glob("*.py"))
        assert revisions, "migratsiya fayllari yo'q"

    def test_every_revision_has_both_directions(self) -> None:
        """Orqaga qaytarib bo'lmaydigan migratsiya ishlab chiqarishda xavfli."""
        for revision in MIGRATIONS_DIR.glob("*.py"):
            source = revision.read_text(encoding="utf-8")
            assert "def upgrade()" in source, f"{revision.name}: upgrade yo'q"
            assert "def downgrade()" in source, f"{revision.name}: downgrade yo'q"


@pytest.mark.slow
class TestMigrationExecution:
    """Migratsiyalar haqiqiy bazada bajariladi."""

    def test_upgrade_creates_every_table(self, tmp_path: Path) -> None:
        db_path = tmp_path / "migrate.db"
        result = _alembic("upgrade", "head", db_path=db_path)
        assert result.returncode == 0, result.stderr

        engine = create_engine(f"sqlite:///{db_path}")
        try:
            tables = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()

        assert set(Base.metadata.tables) <= tables

    def test_downgrade_removes_every_table(self, tmp_path: Path) -> None:
        db_path = tmp_path / "migrate.db"
        assert _alembic("upgrade", "head", db_path=db_path).returncode == 0
        result = _alembic("downgrade", "base", db_path=db_path)
        assert result.returncode == 0, result.stderr

        engine = create_engine(f"sqlite:///{db_path}")
        try:
            tables = set(inspect(engine).get_table_names())
        finally:
            engine.dispose()

        assert not (set(Base.metadata.tables) & tables)

    def test_no_pending_model_changes(self, tmp_path: Path) -> None:
        """Modellar migratsiyalardan oldinda ketib qolmaganini tekshiradi.

        `alembic check` model va migratsiya holatini solishtiradi; farq bo'lsa
        nol bo'lmagan kod qaytaradi.
        """
        db_path = tmp_path / "check.db"
        assert _alembic("upgrade", "head", db_path=db_path).returncode == 0

        result = _alembic("check", db_path=db_path)
        assert result.returncode == 0, (
            "modellar migratsiyalardan farq qiladi — "
            f"`alembic revision --autogenerate` kerak:\n{result.stdout}\n{result.stderr}"
        )
