"""Istisnolar log qatoriga tushadi: tuple, `True`, obyekt (structlog va standart logging).

Regressiya: `exc_info=<istisno obyekti>` berilganda traceback tushib qolardi, ya'ni
handler xatolarining sababi production logida yo'q edi. Xato qatorida foydalanuvchi
kontekstini (user_id, chat_id, handler) ham tekshiramiz: aiogram xato handler'ini
middleware frame'idan keyin chaqiradi.
"""

from __future__ import annotations

import io
import json
import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
import structlog
from aiogram.types import Chat, ErrorEvent, Message, Update, User

from app.presentation import errors as errors_module
from app.presentation.logging_context import HandlerLogContext, UpdateLogContext
from app.shared.config.logging_setup import configure_logging

pytestmark = pytest.mark.unit


def _lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _boom() -> ValueError:
    """Haqiqiy traceback bilan istisno (ko'tarilib, ushlangan)."""
    try:
        raise ValueError("sinov-xato-matni")
    except ValueError as exc:
        return exc


class TestExcInfoForms:
    def test_structlog_with_true(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        try:
            raise ValueError("true-shakl")
        except ValueError:
            structlog.get_logger("t").error("hodisa", exc_info=True)
        (line,) = _lines(stream)
        assert "ValueError: true-shakl" in str(line["exception"])

    def test_structlog_with_tuple(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        err = _boom()
        structlog.get_logger("t").error("hodisa", exc_info=(type(err), err, err.__traceback__))
        (line,) = _lines(stream)
        assert "ValueError: sinov-xato-matni" in str(line["exception"])

    def test_structlog_with_exception_object(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        structlog.get_logger("t").error("hodisa", exc_info=_boom())
        (line,) = _lines(stream)
        assert "ValueError: sinov-xato-matni" in str(line["exception"])

    def test_stdlib_with_exception_object(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        logging.getLogger("aiogram.event").error("kutubxona", exc_info=_boom())
        (line,) = _lines(stream)
        assert "ValueError: sinov-xato-matni" in str(line["exception"])


async def _failing_handler(_event: Any, _data: Any) -> None:
    raise ValueError("sinov-xato-matni")


async def test_error_handler_logs_error_type_message_and_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`errors.py` handler haqiqiy yo'l bilan: xato turi, matni va kontekst (ids) JSON qatorda."""
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)
    monkeypatch.setattr(errors_module, "_notify", AsyncMock())

    update = Update(
        update_id=77,
        message=Message(
            message_id=1,
            date=datetime.now(UTC),
            chat=Chat(id=9, type="private"),
            from_user=User(id=7, is_bot=False, first_name="A"),
            text="x",
        ),
    )
    data: dict[str, Any] = {
        "event_from_user": SimpleNamespace(id=7),
        "event_chat": SimpleNamespace(id=9),
        "handler": SimpleNamespace(callback=_failing_handler),
    }

    async def leaf(event: Any, payload: dict[str, Any]) -> None:
        await _failing_handler(event, payload)

    async def inner(event: Any, payload: dict[str, Any]) -> None:
        await HandlerLogContext()(leaf, event, payload)

    error: Exception | None = None
    try:
        await UpdateLogContext()(inner, update, data)
    except ValueError as exc:
        error = exc
    assert error is not None

    router = errors_module.build_router(container=AsyncMock())
    handler = router.errors.handlers[0].callback
    # aiogram xato handler'ini middleware frame'idan keyin chaqiradi.
    await handler(ErrorEvent(update=update, exception=error))

    failed = [row for row in _lines(stream) if row.get("event") == "update_failed"]
    assert failed, "update_failed qatori yo'q"
    row = failed[0]
    assert "ValueError" in str(row["exception"])
    assert "sinov-xato-matni" in str(row["exception"])
    assert row["update_id"] == 77
    assert row["user_id"] == 7
    assert row["chat_id"] == 9
    assert str(row["handler"]).endswith("_failing_handler")
