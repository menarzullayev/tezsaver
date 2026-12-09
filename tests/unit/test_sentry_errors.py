"""Sentry: hech qanday token, user id yoki matn yuborilmaydi (tg-template-py, o'zgarishsiz).

Qo'shimcha: istisno ushlangan funksiyaning lokal o'zgaruvchilari (matn, ism, token) envelope'da
bo'lmasligi kerak; xato turi bo'lishi shart. Qiymatlar ishga tushirish vaqtida yasaladi.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
import structlog

from app.infrastructure.observability.errors import init_error_reporting
from app.shared.config.logging_setup import configure_logging

pytestmark = pytest.mark.unit

TOKEN = "1234567890:" + "A" * 35


@pytest.fixture
def envelopes(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """Yuboriladigan narsalar: real init, transport o'rniga ro'yxatga yig'iladi."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    configure_logging("INFO")
    init_error_reporting("http://key@127.0.0.1:9/1", "dev")
    client = sentry_sdk.get_client()
    sent: list[Any] = []
    assert client.transport is not None
    monkeypatch.setattr(client.transport, "capture_envelope", sent.append)
    yield sent
    client.close(timeout=0)
    sentry_sdk.get_global_scope().set_client(None)
    root.handlers, root.level = handlers, level
    structlog.reset_defaults()


def events(envelopes: list[Any]) -> list[Any]:
    return [event for envelope in envelopes if (event := envelope.get_event())]


def test_error_reporting_is_off_without_a_dsn() -> None:
    init_error_reporting(None, "dev")

    assert not sentry_sdk.get_client().is_active()


@pytest.mark.parametrize("library", ["logging", "structlog"])
def test_a_logged_error_is_sent_without_ids_or_tokens(envelopes: list[Any], library: str) -> None:
    # Run-time yasaladi: Sentry manba qatorlarini yuboradi, ular ichida bo'lmasin.
    user_id = int("987" + "654321")
    try:
        raise RuntimeError(f"cannot reach https://api.telegram.org/bot{TOKEN}/sendMessage")
    except RuntimeError:
        if library == "logging":
            logging.getLogger("aiogram.event").exception("reply failed user=%s", user_id)
        else:
            structlog.get_logger("app").exception("reply failed", user_id=user_id)

    [event] = events(envelopes)
    sent = json.dumps(event, default=str)
    assert event["logentry"]["message"].startswith("reply failed")
    assert TOKEN not in sent
    assert str(user_id) not in sent
    assert "[token]" in sent


def _values() -> tuple[str, str, str]:
    """Qiymatlar alohida funksiyada yasaladi: xato funksiyasi ularni faqat lokal ushlaydi."""
    return ("salom, men Ali", "Ali-Valiyev", TOKEN)


def _raise_with_locals() -> None:
    text, name, token = _values()
    # Lokal qiymatlar (matn, ism, token) Sentry'da ko'rinmasligi kerak.
    raise RuntimeError(f"sinov-{len(text) + len(name) + len(token)}")


def test_local_variables_are_not_sent_but_the_error_type_is(envelopes: list[Any]) -> None:
    try:
        _raise_with_locals()
    except RuntimeError:
        structlog.get_logger("app").exception("handler failed")

    [event] = events(envelopes)
    sent = json.dumps(event, default=str)
    assert "salom, men Ali" not in sent
    assert "Ali-Valiyev" not in sent
    assert TOKEN not in sent
    assert "RuntimeError" in sent
