"""`requirements.txt` va `requirements-dev.txt` ni `uv.lock` dan qayta yaratadi.

`uv export` paket nomini kichik harfga o'tkazadi va extra'ni (`[curl-cffi]`)
tashlab yuboradi. To'g'ridan-to'g'ri bog'liqliklar `pyproject.toml` da qanday
yozilgan bo'lsa, shunday qaytariladi: testlar va `ytdlp_freshness.py` shunga
tayanadi. Versiyalar faqat lock'dan olinadi.

    uv lock && python scripts/export_requirements.py
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = (
    "# uv.lock dan yaratilgan, qo'lda tahrirlanmaydi. pyproject.toml ni o'zgartiring, keyin:\n"
    "#   uv lock && python scripts/export_requirements.py\n"
)
TARGETS = {"requirements.txt": ["--no-dev"], "requirements-dev.txt": ["--group", "dev"]}


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared() -> dict[str, str]:
    """Normallashtirilgan nom -> pyproject'dagi yozilishi (extra bilan)."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    specs = data["project"]["dependencies"] + data["dependency-groups"]["dev"]
    names: dict[str, str] = {}
    for spec in specs:
        match = re.match(r"([A-Za-z0-9._-]+)(\[[^\]]*\])?", spec)
        if match:
            names[_key(match.group(1))] = match.group(0)
    return names


def main() -> None:
    declared = _declared()
    for target, options in TARGETS.items():
        command = ["uv", "export", "--frozen", "--no-hashes", "--no-emit-project"]
        command += ["--no-header", "--no-annotate", *options]
        output = subprocess.run(  # noqa: S603 - buyruq to'liq o'zgarmas, tashqi kirish yo'q
            command, cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
        ).stdout
        lines = []
        for line in output.splitlines():
            name, separator, rest = line.partition("==")
            lines.append(declared.get(_key(name), name) + separator + rest)
        (ROOT / target).write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"{target}: {len(lines)} qator")


if __name__ == "__main__":
    main()
