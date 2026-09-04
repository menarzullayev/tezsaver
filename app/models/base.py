"""SQLAlchemy asosiy deklarativ sinf va umumiy mixinlar."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import BigInteger, DateTime, Integer, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

#: Avtoinkrement birlamchi kalit uchun tur.
#:
#: MySQL'da `BIGINT` kerak (foydalanuvchi va yuklashlar soni 2^31 dan oshishi
#: mumkin), lekin SQLite avtoinkrementni faqat `INTEGER PRIMARY KEY` uchun
#: qo'llab-quvvatlaydi. `with_variant` ikkala bazada ham to'g'ri ishlashini
#: ta'minlaydi — testlar SQLite'da, ishlab chiqarish MySQL'da.
BigIntPk = BigInteger().with_variant(Integer, "sqlite")

# Indeks va cheklovlar uchun bir xil nomlash konvensiyasi — Alembic
# migratsiyalari barqaror bo'lishi uchun shart.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Barcha modellarning asosi."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utcnow() -> datetime:
    """Vaqt zonasi bilan hozirgi UTC vaqti."""
    return datetime.now(UTC)


class TimestampMixin:
    """`created_at` va `updated_at` maydonlarini qo'shadi."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )
