"""Ish vaqtida o'zgartiriladigan sozlamalarning bazadagi ko'rinishi."""

from __future__ import annotations

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.core.orm import Base, TimestampMixin


class Setting(Base, TimestampMixin):
    """Reyestrdagi standart qiymatning admin tomonidan berilgan o'zgartirilishi.

    Jadvalda faqat **o'zgartirilgan** sozlamalar saqlanadi; qolganlari uchun
    `app.modules.settings.domain.registry` dagi boshlang'ich qiymat ishlatiladi. Shu sababli
    reyestrga yangi sozlama qo'shilganda migratsiya kerak bo'lmaydi.
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    def __repr__(self) -> str:  # pragma: no cover — faqat debug uchun
        return f"<Setting {self.key}={self.value!r}>"
