"""Kutilayotgan so'rovlarni saqlash.

Gate ko'rsatilganda foydalanuvchining asl so'rovi shu yerda saqlanadi va
obunadan keyin **avtomatik** davom ettiriladi. Raqobatchilar tahlilida
`@YuklaydiBot` aynan shu joyda xato qilgani aniqlangan: uning callback'i
`s_check:ig:NULL` — so'rov yo'qoladi va foydalanuvchi havolani qayta
yuborishga majbur bo'ladi (`docs/research/bot-testlari.md`).
"""

from __future__ import annotations

import json
import secrets
from dataclasses import asdict, dataclass

from redis.asyncio import Redis

_KEY = "pending:{token}"

#: Kutilayotgan so'rov qancha vaqt saqlanadi. Foydalanuvchi kanalga obuna
#: bo'lib qaytguncha yetarli, lekin abadiy emas.
PENDING_TTL_SECONDS = 3600


@dataclass(frozen=True, slots=True)
class PendingRequest:
    """Gate tufayli to'xtatilgan so'rov."""

    tg_id: int
    url: str
    platform: str
    media_id: str
    quality: str
    #: Kesish oralig'i (sekund). Sifat tanlash ekrani va gate so'rovni
    #: to'xtatib turadi, ya'ni oraliq shu yerda saqlanmasa yo'qolardi.
    #: Standart `None` — eski yozuvlar ham o'qilaveradi.
    trim_start: float | None = None
    trim_end: float | None = None

    def to_json(self) -> str:
        """Redis'da saqlash uchun."""
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> PendingRequest:
        """Redis'dan o'qish uchun."""
        return cls(**json.loads(raw))


class PendingStore:
    """Kutilayotgan so'rovlarni token bo'yicha saqlaydi."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def save(self, request: PendingRequest) -> str:
        """So'rovni saqlaydi va uni tiklash uchun token qaytaradi."""
        token = secrets.token_urlsafe(9)
        await self._redis.set(_KEY.format(token=token), request.to_json(), ex=PENDING_TTL_SECONDS)
        return token

    async def load(self, token: str) -> PendingRequest | None:
        """Tokenga mos so'rovni qaytaradi; topilmasa `None`."""
        raw = await self._redis.get(_KEY.format(token=token))
        if raw is None:
            return None
        text = raw.decode() if isinstance(raw, bytes) else str(raw)
        try:
            return PendingRequest.from_json(text)
        except (TypeError, ValueError, KeyError):
            return None

    async def discard(self, token: str) -> None:
        """So'rovni o'chiradi (bajarilgandan keyin)."""
        await self._redis.delete(_KEY.format(token=token))
