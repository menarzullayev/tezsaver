"""Yuklashlar va `file_id` keshi.

`MediaCache` — loyihaning eng muhim jadvali: raqobatchilar tahlili ko'rsatdiki,
ular ikki kun oldin yuklangan faylni `file_id` orqali ~1 soniyada qaytaradi
(`docs/research/bot-testlari.md`).
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, BigIntPk, TimestampMixin


class DownloadStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    #: Fayl yuklab olindi, lekin foydalanuvchiga YETIB BORMADI (Telegram
    #: yuborishni rad etdi). `done` deb sanash statistikani yolg'onchi
    #: qilardi: panel muvaffaqiyat ko'rsatardi, odam esa hech narsa
    #: olmagan bo'lardi.
    UNDELIVERED = "undelivered"
    CANCELLED = "cancelled"


class Download(Base, TimestampMixin):
    """Bitta yuklash so'rovi. Yuklashlar tarixining manbai."""

    __tablename__ = "downloads"
    __table_args__ = (
        Index("ix_downloads_user_created", "user_id", "created_at"),
        Index("ix_downloads_status", "status"),
        # `status` qatorlarning ~95% iga mos keladi, ya'ni u yolg'iz o'zi
        # sana filtrini tezlashtirmaydi: `/stats` dagi «bugungi» sanoq 30M
        # qatorda 28 soniya edi, shu indeks bilan 59 ms (miqyos.md).
        Index("ix_downloads_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    media_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    quality: Mapped[str] = mapped_column(String(16), nullable=False)

    status: Mapped[str] = mapped_column(String(16), default=DownloadStatus.PENDING, nullable=False)
    error_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: Xom xato matni — nosozlikni QIDIRISH uchun. `error_key` faqat
    #: foydalanuvchiga ko'rsatiladigan toifa: 2026-09-10 da 20 ta
    #: nosozlikning 14 tasi `error.extract_failed` edi va nega ekanini
    #: hech kim bila olmasdi. Qisqartiriladi va faqat xato SINFI bilan
    #: birga saqlanadi — havola va token ichiga tushmasin.
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)

    file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    from_cache: Mapped[bool] = mapped_column(default=False, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MediaCache(Base, TimestampMixin):
    """`(platforma, media_id, sifat) -> file_id` keshi.

    Kesh hit'da yt-dlp umuman ishga tushmaydi: disk band bo'lmaydi, protsessor
    yuklanmaydi va Telegram fayl chegarasi ham chetlab o'tiladi.
    """

    __tablename__ = "media_cache"
    __table_args__ = (
        UniqueConstraint(
            "platform",
            "media_id",
            "quality",
            "item_index",
            "is_paid",
            name="media_cache_identity",
        ),
        Index("ix_media_cache_last_used", "last_used_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPk, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    media_id: Mapped[str] = mapped_column(String(255), nullable=False)
    quality: Mapped[str] = mapped_column(String(16), nullable=False)
    # Karusel/albom elementining tartib raqami. Oddiy media uchun 0.
    # Har element alohida kesh yozuvi bo'lishi uchun identifikatorga kiradi.
    # server_default: migratsiyada mavjud qatorlarni to'ldirish uchun.
    item_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

    # Stars evaziga sotilgan nusxa. Bepul so'rov bunday yozuvni ko'rmaydi —
    # aks holda birinchi xaridordan keyin fayl hammaga bepul tarqalardi.
    # Identifikatorga kiradi: bir xil video ikkala keshda yashashi mumkin.
    is_paid: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )

    file_id: Mapped[str] = mapped_column(String(255), nullable=False)
    file_unique_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    media_type: Mapped[str] = mapped_column(String(16), default="video", nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploader: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: `@kanal` ko'rinishidagi handle. `uploader` dan alohida saqlanadi:
    #: caption avval shuni ko'rsatadi, topilmasa ko'rinadigan nomga tushadi.
    #: Ilgari kesh faqat nomni saqlardi va bir xil video birinchi
    #: yuklashda `@jawed`, keshdan esa `jawed` bo'lib chiqardi.
    uploader_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    view_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    #: Instagram posti: to'liq matn, layk va izohlar, mualliflar. Kesh hit'da
    #: ham caption birinchi yuklashdagidek chiqishi uchun — `uploader_id` dagi
    #: saboq: kesh saqlamagan maydon ikkinchi so'rovchida yo'qolardi.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    like_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    #: Vergul bilan: Instagram username'ida vergul bo'lmaydi.
    authors: Mapped[str | None] = mapped_column(Text, nullable=True)

    hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
