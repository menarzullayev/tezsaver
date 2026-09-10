"""Admin paneli raqamlarining oldindan hisoblangan nusxasi.

Panel o'n uchta yig'ma so'rov bajaradi va ularning to'rttasi `downloads`
jadvalining butun `status='done'` qismini o'qiydi. 2026-09-10 miqyos
o'lchovi (`docs/10-operations/miqyos.md`): 30M yuklashda panel **133
soniya** yig'ilardi, 100M da esa ~440 soniya. Telegram callback javobini
~10 soniya kutadi — ya'ni panel umuman ochilmasdi.

Uchta yechim o'lchandi (10M foydalanuvchi, 30M yuklash):

| yo'l | vaqt |
| --- | --- |
| indekslar bilan jonli hisoblash | 53.7 s |
| taxminiy `COUNT` + indeks | 23.3 s (va son aniq emas) |
| **shu jadval** | **0.2 ms** |

Redis keshi ham shuncha tez, lekin kesh bo'sh bo'lganda birinchi admin
baribir to'liq hisoblashni kutadi va Redis qayta ishga tushganda hammasi
yo'qoladi. Bu yerda esa qiymatni kunlik tozalash taymeri yozadi.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, BigIntPk, TimestampMixin


class StatsSnapshot(Base, TimestampMixin):
    """Yig'ilgan ko'rsatkichlarning JSON nusxasi.

    Jadvalda doim bitta qator bo'ladi (`id = 1`): tarix saqlanmaydi, chunki
    panel faqat oxirgi holatni ko'rsatadi.
    """

    __tablename__ = "stats_snapshot"

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: Raqamlar qachon hisoblangani — panel shuni "N soat oldin" deb ko'rsatadi.
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    #: Oxirgi hisoblash necha soniya olgani. `collect()` shunga qarab
    #: qaror qiladi: kichik bazada jonli hisoblash arzon va panel doim
    #: yangi bo'ladi, katta bazada esa faqat taymer yozgan nusxa o'qiladi.
    compute_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
