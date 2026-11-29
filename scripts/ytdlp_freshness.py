"""Qadalgan yt-dlp eskirmaganini tekshiradi.

Ishlatish:
    python scripts/ytdlp_freshness.py            # ko'rsatadi
    python scripts/ytdlp_freshness.py --max-age 30   # eskisiga 1 qaytaradi

**Nega kerak.** yt-dlp deyarli har hafta chiqadi va har relizi buzilgan
ekstraktorlarni tuzatadi — platformalar qarshi choralarni tez-tez
o'zgartiradi. Loyiha qoidasi bo'yicha versiya qat'iy qadalgan
(`yt-dlp[curl-cffi]==...`), ya'ni u O'Z-O'ZIDAN yangilanmaydi.

2026-09-10 da o'lchandi: qadalgan `2026.8.19` **eng yangisi bo'lib
chiqdi** — yt-dlp shundan beri chiqmagan. Ya'ni o'sha kungi 14 ta
`extract_failed` ning sababi eskirgan ekstraktor EMAS. Bu skript aynan
shu farazni tekshirish uchun yozilgan va uni rad etdi; endi u drift
paydo bo'lganda avtomatik aytadi, taxmin qilinmaydi.

Tarmoqqa chiqadi (PyPI JSON). Tarmoq bo'lmasa 0 qaytaradi va shuni
aytadi — bu tekshiruv CI'ni tarmoq uzilgani uchun bloklamasligi kerak.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

PYPI = "https://pypi.org/pypi/yt-dlp/json"
REQUIREMENTS = Path(__file__).resolve().parent.parent / "requirements.txt"
_PIN = re.compile(r"^yt-dlp(?:\[[^\]]+\])?==(?P<version>\S+)", re.MULTILINE)


def pinned_version() -> str:
    """`requirements.txt` dagi qadalgan versiya."""
    match = _PIN.search(REQUIREMENTS.read_text())
    if match is None:
        raise SystemExit(f"{REQUIREMENTS} da `yt-dlp==` qatori topilmadi")
    return match.group("version")


def released_at(version: str, payload: dict) -> datetime | None:
    """Berilgan versiyaning chiqarilgan sanasi."""
    files = payload.get("releases", {}).get(version) or []
    stamps = [f["upload_time_iso_8601"] for f in files if f.get("upload_time_iso_8601")]
    if not stamps:
        return None
    return datetime.fromisoformat(min(stamps).replace("Z", "+00:00"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--max-age",
        type=int,
        default=0,
        help="Shuncha kundan eski bo'lsa 1 qaytariladi (0 = faqat ko'rsatish)",
    )
    args = parser.parse_args()

    pinned = pinned_version()
    try:
        with urllib.request.urlopen(PYPI, timeout=30) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"PyPI o'qilmadi ({exc}) — tekshiruv o'tkazib yuborildi", file=sys.stderr)
        return 0

    latest = payload["info"]["version"]
    stamp = released_at(pinned, payload)
    age = (datetime.now(UTC) - stamp).days if stamp else None

    print(f"qadalgan : {pinned}" + (f" ({age} kunlik)" if age is not None else ""))
    print(f"eng yangi: {latest}")

    if pinned == latest:
        print("holat    : yangi")
        return 0

    print(
        f"holat    : ESKIRGAN — pyproject.toml da {latest} ga ko'taring, keyin export_requirements.py"
    )
    if args.max_age and age is not None and age > args.max_age:
        print(f"          ({age} kun > {args.max_age} kun chegarasi)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
