"""Healthchecks.io heartbeat: bot va worker uchun daqiqalik tsikl.

Ishga tushganda `/start`. Keyin har daqiqada: `getMe` (Telegram vaqt belgisini yangilaydi),
tayyorlik tekshiruvi va bitta ping: tayyor bo'lsa oddiy, aks holda `/fail`. Ping kaliti bo'lmasa
hech narsa yuborilmaydi va HTTP sessiya ochilmaydi, lekin tsikl baribir ishlaydi (getMe va
tayyorlik). URL kalitni o'z ichiga oladi: log'ga faqat slug va signal yoziladi.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp
import structlog

logger = structlog.get_logger(__name__)

BASE_URL = "https://hc-ping.com"
INTERVAL_S = 60.0

Check = Callable[[], Awaitable[bool]]
Pulse = Callable[[], Awaitable[None]]


def ping_url(key: str, slug: str, signal: str = "") -> str:
    return f"{BASE_URL}/{key}/{slug}{signal}?create=1"


async def _send(session: aiohttp.ClientSession, key: str, slug: str, signal: str) -> None:
    try:
        async with session.get(ping_url(key, slug, signal)) as response:
            response.raise_for_status()
    except (aiohttp.ClientError, TimeoutError) as error:
        logger.warning(
            "heartbeat_ping_failed",
            slug=slug,
            signal=signal or "ok",
            error_type=type(error).__name__,
        )


async def tick(
    session: aiohttp.ClientSession | None,
    key: str,
    slug: str,
    *,
    is_ready: Check,
    pulse: Pulse | None = None,
) -> bool:
    """Bir daqiqa: pulse (agar bor bo'lsa), tayyorlik, so'ng ping (sessiya bo'lsa)."""
    if pulse is not None:
        try:
            await pulse()
        except Exception as error:  # muvaffaqiyatsiz pulse Telegram vaqtini eskirtiradi, xolos
            logger.warning("heartbeat_pulse_failed", slug=slug, error_type=type(error).__name__)
    ready = await is_ready()
    if session is not None:
        await _send(session, key, slug, "" if ready else "/fail")
    return ready


async def _beat(
    session: aiohttp.ClientSession | None,
    key: str,
    slug: str,
    is_ready: Check,
    pulse: Pulse | None,
) -> None:
    # Avval tick, keyin uyqu: birinchi pulse va tekshiruv darhol bo'ladi.
    while True:
        await tick(session, key, slug, is_ready=is_ready, pulse=pulse)
        await asyncio.sleep(INTERVAL_S)


async def _run(key: str, slug: str, is_ready: Check, pulse: Pulse | None) -> None:
    if not key:
        await _beat(None, key, slug, is_ready, pulse)
        return
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        await _send(session, key, slug, "/start")
        await _beat(session, key, slug, is_ready, pulse)


def start_heartbeat(
    key: str, slug: str, *, is_ready: Check, pulse: Pulse | None = None
) -> asyncio.Task[None] | None:
    """Daqiqalik tsiklni ishga tushiradi. Pulse bor jarayon (bot, worker) tsiklni doim ishlatadi."""
    if not key and pulse is None:
        return None
    return asyncio.create_task(_run(key, slug, is_ready, pulse))


async def stop_heartbeat(task: asyncio.Task[Any] | None) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
