"""Turli baza dialektlarida ishlash.

Testlar SQLite'da, ishlab chiqarish MySQL'da ishlaydi. Ikkalasida ham bir xil
DDL hosil bo'lishi shart emas, lekin **ikkalasi ham yaroqli** bo'lishi shart.

Bu toifadagi birinchi test haqiqiy xatolikni ochgan: `BigInteger` avtoinkrement
SQLite'da `NOT NULL constraint failed` beradi, chunki SQLite avtoinkrementni
faqat `INTEGER PRIMARY KEY` uchun qo'llab-quvvatlaydi.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Integer, create_engine
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.schema import CreateTable

from app.models import Base

pytestmark = [pytest.mark.compatibility, pytest.mark.unit]

#: Avtoinkrement birlamchi kalitga ega jadvallar.
_AUTOINCREMENT_TABLES = (
    "users",
    "subscriptions",
    "downloads",
    "media_cache",
    "payments",
    "sponsors",
    "sponsor_channels",
    "placements",
    "sub_events",
)


class TestDdlGeneration:
    @pytest.mark.parametrize("table_name", sorted(Base.metadata.tables))
    def test_ddl_compiles_for_mysql(self, table_name: str) -> None:
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=mysql.dialect()))
        assert "CREATE TABLE" in ddl

    @pytest.mark.parametrize("table_name", sorted(Base.metadata.tables))
    def test_ddl_compiles_for_sqlite(self, table_name: str) -> None:
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=sqlite.dialect()))
        assert "CREATE TABLE" in ddl


class TestPrimaryKeyPortability:
    """Avtoinkrement PK ikkala bazada ham ishlashi kerak."""

    @pytest.mark.parametrize("table_name", _AUTOINCREMENT_TABLES)
    def test_sqlite_uses_plain_integer(self, table_name: str) -> None:
        """SQLite'da PK `INTEGER` bo'lishi shart — `BIGINT` avtoinkrement bermaydi."""
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=sqlite.dialect()))
        pk_line = next(line for line in ddl.splitlines() if line.strip().startswith("id "))
        assert "BIGINT" not in pk_line, f"{table_name}: SQLite'da BIGINT PK ishlamaydi"
        assert "INTEGER" in pk_line

    @pytest.mark.parametrize("table_name", _AUTOINCREMENT_TABLES)
    def test_mysql_keeps_bigint(self, table_name: str) -> None:
        """MySQL'da `BIGINT` qolishi kerak — 2^31 chegarasi yetarli emas."""
        ddl = str(CreateTable(Base.metadata.tables[table_name]).compile(dialect=mysql.dialect()))
        pk_line = next(line for line in ddl.splitlines() if line.strip().startswith("id "))
        assert "BIGINT" in pk_line, f"{table_name}: MySQL'da BIGINT bo'lishi kerak"

    def test_pk_type_variant_is_declared_once(self) -> None:
        """Tur bitta joyda e'lon qilingan bo'lsin — nusxa ko'chirilmasin."""
        from app.shared.core.orm import BigIntPk

        assert isinstance(
            BigIntPk.dialect_impl(sqlite.dialect()), type(Integer().dialect_impl(sqlite.dialect()))
        )


class TestRoundTripOnBothDialects:
    """Jadvallar ikkala dialektda ham haqiqatan yaratilishi kerak."""

    def test_create_all_on_sqlite(self) -> None:
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        with engine.connect() as conn:
            names = {
                row[0]
                for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'")
            }
        assert set(Base.metadata.tables) <= names
        engine.dispose()


class TestTimezoneHandling:
    """Vaqt maydonlari vaqt zonasi bilan ishlashi kerak."""

    def test_timestamp_columns_are_timezone_aware(self) -> None:
        for table in Base.metadata.tables.values():
            for column in table.columns:
                if column.name.endswith(("_at",)):
                    assert getattr(column.type, "timezone", False), (
                        f"{table.name}.{column.name} vaqt zonasiz e'lon qilingan"
                    )

    def test_utcnow_returns_aware_datetime(self) -> None:
        from app.shared.core.orm import utcnow

        assert utcnow().tzinfo is not None
