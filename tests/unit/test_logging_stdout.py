"""Loglash stdout'ga JSON yozadi: systemd/journald o'qiydi (0008.78, 0008.79).

Har bir test o'z `StringIO` oqimini beradi, shuning uchun jarayonning global holati
(root handlerlar) testlar orasida qoladi, lekin chiqish aralashmaydi.
"""

from __future__ import annotations

import io
import json
import logging
from typing import Any, cast

import pytest
import structlog

from app.shared.config.logging_setup import configure_logging, level_number, mask

pytestmark = pytest.mark.unit


def _lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


class TestJsonOutput:
    def test_each_line_is_one_json_object_with_level_and_event(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        structlog.get_logger("test").info("sinov_hodisa", user_id=42)

        (record,) = _lines(stream)
        assert record["event"] == "sinov_hodisa"
        assert record["level"] == "info"
        assert record["user_id"] == 42

    def test_stdlib_records_go_through_the_same_chain(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        logging.getLogger("aiogram.event").warning("kutubxona_ogohlantirish")

        (record,) = _lines(stream)
        assert record["event"] == "kutubxona_ogohlantirish"
        assert record["logger"] == "aiogram.event"

    def test_traceback_is_a_field_not_a_multiline_record(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        try:
            raise ValueError("xato-matni")
        except ValueError:
            structlog.get_logger("test").exception("istisno")

        (record,) = _lines(stream)
        assert "ValueError: xato-matni" in str(record["exception"])


class TestRedaction:
    def test_secret_keys_and_bot_tokens_are_masked(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        token = "123456789:" + "A" * 35
        structlog.get_logger("test").info("kirish", api_token="SIR", note=f"bot {token}")

        (record,) = _lines(stream)
        assert record["api_token"] == "***"
        assert token not in json.dumps(record)

    def test_mask_is_recursive(self) -> None:
        assert mask({"password": "x", "nested": {"cookie": "y", "ok": 1}}) == {
            "password": "***",
            "nested": {"cookie": "***", "ok": 1},
        }


class TestDiagnose:
    def test_local_values_stay_out_unless_diagnose_is_on(self) -> None:
        # Qiymat ish vaqtida yasaladi: skanerlar kodda o'xshash sirni ko'rmasin.
        secret = "-".join(["LOKAL", "QIYMAT", str(40 + 2)])

        def boom(password: str) -> None:
            raise RuntimeError("sinov")

        off = io.StringIO()
        configure_logging("DEBUG", stream=off, diagnose=False)
        try:
            boom(secret)
        except RuntimeError:
            structlog.get_logger("test").exception("istisno")
        assert secret not in off.getvalue()

        on = io.StringIO()
        configure_logging("DEBUG", stream=on, diagnose=True)
        try:
            boom(secret)
        except RuntimeError:
            structlog.get_logger("test").exception("istisno")
        assert secret in on.getvalue()


class TestLevelsAndRuntimeChange:
    def test_extra_levels_are_registered(self) -> None:
        assert level_number("TRACE") == 5
        assert level_number("success") == 25

    def test_trace_and_success_are_emitted_at_their_level(self) -> None:
        stream = io.StringIO()
        configure_logging("TRACE", stream=stream)
        logging.getLogger("t").log(level_number("TRACE"), "iz")
        logging.getLogger("t").log(level_number("SUCCESS"), "muvaffaqiyat")
        assert "iz" in stream.getvalue()
        assert "muvaffaqiyat" in stream.getvalue()

    def test_repeated_configuration_keeps_one_handler_and_no_duplicates(self) -> None:
        stream = io.StringIO()
        configure_logging("INFO", stream=stream)
        configure_logging("DEBUG", stream=stream)
        configure_logging("WARNING", stream=stream)
        structlog.get_logger("test").warning("bir_marta")

        assert len(logging.getLogger().handlers) == 1
        assert stream.getvalue().count("bir_marta") == 1

    def test_invalid_format_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="LOG_FORMAT"):
            configure_logging("INFO", log_format=cast(Any, "xml"))
