"""sops qoidalari: shifrlangan fayllar yagona shablon bo'yicha, ochiq sir yo'q.

Kalit (age recipient) ochiq ma'lumot; shifrlangan fayl `sops:` metadata bloki bilan bo'ladi.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
AGE_RECIPIENT = re.compile(r"^age1[a-z0-9]{50,}$")


def _rules() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / ".sops.yaml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_creation_rule_uses_one_age_recipient() -> None:
    rules = _rules()["creation_rules"]
    assert len(rules) == 1
    rule = rules[0]
    assert AGE_RECIPIENT.match(rule["age"]), "age recipient format noto'g'ri"
    assert "PRIVATE" not in (ROOT / ".sops.yaml").read_text(encoding="utf-8").upper()


def test_creation_rule_matches_only_secret_files() -> None:
    pattern = re.compile(_rules()["creation_rules"][0]["path_regex"])
    assert pattern.search("secrets/monitoring.sops.yaml")
    assert pattern.search(r"secrets\sentry.sops.yaml")
    assert not pattern.search("secrets/monitoring.yaml")
    assert not pattern.search(".env")


def test_every_committed_secret_file_is_encrypted() -> None:
    folder = ROOT / "secrets"
    for path in folder.glob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
        assert "sops" in data, f"{path.name}: sops metadata yo'q — ochiq holatda"


def test_plaintext_secret_names_are_ignored_by_git() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "secrets/*" in lines
    assert "!secrets/*.sops.yaml" in lines
