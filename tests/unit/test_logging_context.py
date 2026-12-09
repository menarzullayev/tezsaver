"""Kontekst (0008.76): aiogram middleware'lari update/user/chat/handler id'larini bog'laydi.

Faqat raqamli id'lar; tozalash har yangilanishdan keyin.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
import structlog
from aiogram.types import Chat, Message, TelegramObject, Update, User

from app.presentation.logging_context import HandlerLogContext, UpdateLogContext

pytestmark = pytest.mark.unit


async def on_message(*_: Any) -> None: ...


async def test_middlewares_bind_numeric_ids_and_clear_after() -> None:
    update = Update.model_validate(
        {
            "update_id": 5,
            "message": {
                "message_id": 1,
                "date": 0,
                "chat": {"id": 9, "type": "private"},
                "from": {"id": 7, "is_bot": False, "first_name": "u"},
                "text": "hi",
            },
        }
    )
    seen: dict[str, Any] = {}

    async def leaf(_event: Any, _data: dict[str, Any]) -> None:
        seen.update(structlog.contextvars.get_contextvars())

    async def inner(event: Any, data: dict[str, Any]) -> None:
        await HandlerLogContext()(leaf, event, data)

    data = {
        "event_from_user": SimpleNamespace(id=7),
        "event_chat": SimpleNamespace(id=9),
        "handler": SimpleNamespace(callback=on_message),
    }
    structlog.contextvars.bind_contextvars(stale="x")
    await UpdateLogContext()(inner, update, data)

    assert seen["update_id"] == 5
    assert (seen["user_id"], seen["chat_id"], seen["event_type"]) == (7, 9, "message")
    assert seen["handler"].endswith("on_message")
    assert "stale" not in seen
    assert structlog.contextvars.get_contextvars() == {}


@pytest.mark.parametrize("name", ["username", "phone_number", "text"])
async def test_no_personal_text_is_bound(name: str) -> None:
    seen: dict[str, Any] = {}

    async def leaf(_event: Any, _data: dict[str, Any]) -> None:
        seen.update(structlog.contextvars.get_contextvars())

    await UpdateLogContext()(
        leaf,
        cast("TelegramObject", SimpleNamespace(update_id=1)),
        {
            "event_from_user": SimpleNamespace(id=7, username="secret_name"),
        },
    )
    assert name not in seen
    assert "secret_name" not in str(seen)


async def test_concurrent_failing_updates_keep_their_own_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """30 parallel updates fail: every error line carries its own update/user/chat ids.

    Regressiya: kontekst xato paytida tozalanardi, shuning uchun update_failed qatorida
    user_id, chat_id va handler yo'q edi.
    """
    import io as _io

    from aiogram import Bot, Dispatcher

    from app.presentation import errors as errors_module
    from app.shared.config.logging_setup import configure_logging

    stream = _io.StringIO()
    configure_logging("INFO", stream=stream)
    monkeypatch.setattr(errors_module, "_notify", AsyncMock())

    dp = Dispatcher()
    dp.update.outer_middleware(UpdateLogContext())
    dp.message.middleware(HandlerLogContext())

    async def fails(message: Message) -> None:
        await asyncio.sleep(0.001 * (message.message_id % 3))
        raise ValueError("boom")

    dp.message.register(fails)
    router = errors_module.build_router(container=AsyncMock())
    dp.include_router(router)

    def update(n: int) -> Update:
        message = Message(
            message_id=n,
            date=datetime.now(UTC),
            chat=Chat(id=-n, type="private"),
            from_user=User(id=1000 + n, is_bot=False, first_name="A"),
            text="t",
        )
        return Update(update_id=n, message=message)

    bot = Bot("123456:" + "A" * 35)
    await asyncio.gather(
        *(asyncio.create_task(dp.feed_update(bot, update(n))) for n in range(1, 31))
    )

    rows = [
        json.loads(line) for line in stream.getvalue().splitlines() if '"update_failed"' in line
    ]
    by_update = {row["update_id"]: row for row in rows}
    assert set(by_update) == set(range(1, 31))
    for n in range(1, 31):
        assert by_update[n]["user_id"] == 1000 + n
        assert by_update[n]["chat_id"] == -n
        assert "fails" in by_update[n]["handler"]
