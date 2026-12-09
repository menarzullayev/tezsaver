"""`deploy/journal_summary.sh`: xabar uchun jurnal qisqartmasi (jq shart emas).

JSON qatordan vaqt, daraja, hodisa va xato turi olinadi; boshqa qatorlar o'zgarmaydi.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]

JSON_ERROR = json.dumps(
    {
        "event": "download_failed",
        "level": "error",
        "timestamp": "2026-12-09T10:00:00Z",
        "exception": (
            'Traceback (most recent call last):\n  File "x.py", line 1\nValueError: kutilmagan'
        ),
    },
    ensure_ascii=False,
)
JSON_INFO = json.dumps({"event": "started", "level": "info", "timestamp": "2026-12-09T10:00:01Z"})
PLAIN = "Started tezsaver.service."


def _run(stdin: str) -> str:
    # Buyruq qat'iy (literal) va ish papkasi repo ildizi: ochiq kirish yo'q.
    result = subprocess.run(
        ["/bin/bash", "deploy/journal_summary.sh"],
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
        cwd=REPO,
    )
    return result.stdout


@pytest.mark.skipif(not Path("/bin/bash").exists(), reason="/bin/bash yo'q (Linux CI)")
class TestJournalSummary:
    def test_json_error_gives_time_level_event_and_error_type(self) -> None:
        out = _run(JSON_ERROR + "\n")
        assert out.strip() == "2026-12-09T10:00:00Z error download_failed — ValueError: kutilmagan"

    def test_json_info_has_no_error_part(self) -> None:
        assert _run(JSON_INFO + "\n").strip() == "2026-12-09T10:00:01Z info started"

    def test_plain_lines_pass_through_unchanged(self) -> None:
        assert _run(PLAIN + "\n") == PLAIN + "\n"

    def test_mixed_input_keeps_order(self) -> None:
        out = _run("\n".join([PLAIN, JSON_INFO, JSON_ERROR]) + "\n")
        lines = out.strip().splitlines()
        assert lines[0] == PLAIN
        assert lines[1].endswith("info started")
        assert lines[2].endswith("ValueError: kutilmagan")

    def test_broken_json_does_not_crash_the_summary(self) -> None:
        out = _run('{"event": "yarim"\n')
        assert "yarim" in out
        assert "Traceback" not in out
