"""Build the golden fixture: what the JSON catalogue renders today, for every key and language.

Run once, before the texts move to Fluent: `python tests/fixtures/make_i18n_golden.py`.
The output (`i18n_golden.json`, sha256 per rendered text) is the oracle for the parity test:
`uz` must be byte-identical, ru/en/tg must stay as they are today.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from app.shared.i18n.catalog import CATALOG

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
OUT = Path(__file__).with_name("i18n_golden.json")

# Argument samples: plain, empty, HTML-special, long (above fluent.runtime's 2500 default), numeric.
SAMPLES: dict[str, str] = {
    "plain": "Ali",
    "empty": "",
    "html": "<b>&\"'</b>",
    "long": "ab" * 3000,
    "number": "1234567",
}


def main() -> None:
    golden: dict[str, str] = {}

    def digest(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    for lang, entries in CATALOG.items():
        for key, template in entries.items():
            names = sorted(set(PLACEHOLDER.findall(template)))
            if not names:
                golden[f"{lang}|{key}|-"] = digest(template)
                continue
            for sample_name, value in SAMPLES.items():
                params = dict.fromkeys(names, value)
                golden[f"{lang}|{key}|{sample_name}"] = digest(template.format(**params))
    OUT.write_text(json.dumps(golden, indent=0, sort_keys=True), encoding="utf-8")
    sys.stdout.write(f"{len(golden)} golden entries -> {OUT}\n")


if __name__ == "__main__":
    main()
