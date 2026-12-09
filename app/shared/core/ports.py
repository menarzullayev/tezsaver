"""Portlar: shared qatlam modullarga bog'liq bo'lmasligi uchun."""

from __future__ import annotations

from typing import Any, Protocol


class SettingsReader(Protocol):
    """Sozlamalarni o'qish: `SettingsService` shu shartnomani qanoatlantiradi."""

    async def get_bool(self, key: str) -> bool: ...

    async def get_str(self, key: str) -> str: ...

    async def get_list(self, key: str) -> list[Any]: ...
