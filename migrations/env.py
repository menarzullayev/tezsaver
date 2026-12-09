"""Alembic muhiti.

Ulanish URL'i `alembic.ini` dan emas, `BootstrapSettings` dan olinadi —
shunda `.env` yagona manba bo'lib qoladi va parol ikki joyda saqlanmaydi.
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.models import Base
from app.shared.config.settings import BootstrapSettings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    """Asinxron ulanish URL'i: muhit o'zgaruvchisi (`DB_URL`, `DATABASE_URL`), so'ng `.env`.

    Muhit o'zgaruvchisi db-matrix uchun: CI migratsiyani BOT_TOKEN'siz ishga tushiradi.

    **`DB_URL`, `DB_SYNC_URL` emas.** Nom chalg'itadi: `DB_SYNC_URL`
    Alembic uchundek ko'rinadi, lekin uni faqat `deploy/` dagi qobiq
    skriptlari o'qiydi. Boshqa bazaga yo'naltirish uchun `DB_URL` ni
    bering — `DB_SYNC_URL` ni o'zgartirish JIMGINA e'tiborsiz qoladi va
    migratsiya ishlab chiqarish bazasiga tushadi.
    """
    return os.environ.get("DB_URL") or os.environ.get("DATABASE_URL") or BootstrapSettings().DB_URL


def _skip_sqlite_foreign_keys(
    _object: object, _name: str | None, type_: str, _reflected: bool, _compare_to: object
) -> bool:
    """SQLite'da tashqi kalitlarni solishtirmaydi.

    SQLite `ALTER TABLE` bilan constraint qo'sha olmaydi va `users` kabi ota
    jadvalni `batch_alter_table` bilan qayta qurish CASCADE orqali bola
    qatorlarni o'chiradi. Ya'ni SQLite'da FK farqi migratsiya bilan
    tuzatilmaydi — uni `alembic check` ga solishtirtirish faqat testni
    yiqitadi. Ishlab chiqarish MySQL'da, u yerda solishtiruv to'liq qoladi.
    """
    return type_ != "foreign_key_constraint"


def run_migrations_offline() -> None:
    """SQL skriptini generatsiya qilish (bazaga ulanmasdan)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        include_object=(
            _skip_sqlite_foreign_keys if _database_url().startswith("sqlite") else None
        ),
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Ochiq ulanishda migratsiyalarni bajaradi."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_object=(_skip_sqlite_foreign_keys if connection.dialect.name == "sqlite" else None),
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Asinxron engine bilan migratsiyalarni bajaradi."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _database_url()

    engine = async_engine_from_config(configuration, prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    """Bazaga ulanib migratsiyalarni bajaradi."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
