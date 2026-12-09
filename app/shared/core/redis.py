"""Redis ulanishi — FSM, kesh, limitlar va sozlama invalidatsiyasi uchun."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import TypeVar, cast

from redis.asyncio import Redis

_T = TypeVar("_T")


async def redis_value(call: Awaitable[_T] | _T) -> _T:
    """Redis buyrug'ining natijasini kutadi.

    redis-py 5 stublari har buyruqni `Awaitable[T] | T` deb belgilaydi (sinxron va
    asinxron mijoz bir xil stublardan foydalanadi). `redis.asyncio` esa doim
    awaitable qaytaradi, shuning uchun uni shu yerda tor tipga keltiramiz.
    """
    return await cast(Awaitable[_T], call)


def make_redis(url: str, *, decode_responses: bool = True) -> Redis:
    """Redis mijozini yaratadi.

    Args:
        url: `redis://host:port/db` ko'rinishidagi ulanish satri.
        decode_responses: `True` bo'lsa qiymatlar `str` sifatida qaytadi.
    """
    return cast(Redis, Redis.from_url(url, decode_responses=decode_responses))


async def ping(client: Redis) -> bool:
    """Ulanish tirikligini tekshiradi."""
    try:
        return bool(await client.ping())
    except Exception:
        return False
