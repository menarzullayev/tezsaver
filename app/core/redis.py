"""Redis ulanishi — FSM, kesh, limitlar va sozlama invalidatsiyasi uchun."""

from __future__ import annotations

from redis.asyncio import Redis


def make_redis(url: str, *, decode_responses: bool = True) -> Redis:
    """Redis mijozini yaratadi.

    Args:
        url: `redis://host:port/db` ko'rinishidagi ulanish satri.
        decode_responses: `True` bo'lsa qiymatlar `str` sifatida qaytadi.
    """
    return Redis.from_url(url, decode_responses=decode_responses)


async def ping(client: Redis) -> bool:
    """Ulanish tirikligini tekshiradi."""
    try:
        return bool(await client.ping())
    except Exception:
        return False
