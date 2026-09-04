"""Kunlik salomatlik tekshiruvi.

ADR-006 da qayd etilgan risk: ekstraktor uchun fallback yo'q, ya'ni yt-dlp
buzilsa yoki eskirsa bot jim turib ishlamay qoladi. Bu skript aynan shuni
ushlaydi va **hech narsani avtomatik yangilamaydi** — versiyalar `==` bilan
qadalgan (CLAUDE.md), ko'tarish commit orqali, CI dan o'tib bo'ladi.

Uch narsani tekshiradi:

1. `pytest -m network` — haqiqiy yuklash hali ishlaydimi (platformalar
   o'zgarganini shu ko'rsatadi);
2. PyPI'dagi yt-dlp versiyasi o'rnatilganidan yangiroqmi;
3. `tezsaver` servisi ishlab turibdimi.

Muammo topilsa adminlarga Telegram orqali xabar yuboradi. Token topilmasa
xabar yuborilmaydi, lekin tekshiruv baribir bajariladi va natija chiqadi.

Ishlatish:

    .venv/bin/python scripts/healthcheck.py

Chiqish kodi: muammo bo'lmasa 0, aks holda 1 (systemd jurnaliga tushadi).
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
from loguru import logger

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config.settings import BootstrapSettings  # noqa: E402

PYPI_URL = "https://pypi.org/pypi/yt-dlp/json"
NETWORK_TEST_TIMEOUT_S = 600
HTTP_TIMEOUT_S = 30


@dataclass
class Health:
    """Tekshiruv natijasi."""

    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.problems


def build_report(health: Health) -> str:
    """Telegram uchun xabar matnini quradi (oddiy matn, HTML emas)."""
    if health.healthy:
        lines = ["✅ TezSaver: kunlik tekshiruv muammosiz"]
    else:
        lines = ["⚠️ TezSaver: kunlik tekshiruvda muammo", ""]
        lines += [f"• {item}" for item in health.problems]

    if health.notes:
        lines += ["", "Qo'shimcha:"]
        lines += [f"• {item}" for item in health.notes]
    return "\n".join(lines)


def is_newer(latest: str, installed: str) -> bool:
    """yt-dlp versiyasini solishtiradi (`2026.8.19` ko'rinishida).

    Nuqta bilan ajratilgan sonlar leksik emas, sonli tartibda solishtiriladi:
    aks holda `2026.10.1` < `2026.8.19` bo'lib chiqardi.
    """

    def parts(value: str) -> tuple[int, ...]:
        out: list[int] = []
        for chunk in value.split("."):
            digits = "".join(ch for ch in chunk if ch.isdigit())
            out.append(int(digits) if digits else 0)
        return tuple(out)

    return parts(latest) > parts(installed)


def check_network_tests() -> str | None:
    """Haqiqiy yuklash testlarini o'tkazadi. Muammo matnini yoki `None` qaytaradi."""
    try:
        result = subprocess.run(  # noqa: S603 — sobit argumentlar
            [
                str(BASE_DIR / ".venv" / "bin" / "pytest"),
                "-m",
                "network",
                "--override-ini=addopts=",
                "-q",
            ],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=NETWORK_TEST_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return f"tarmoq testlari {NETWORK_TEST_TIMEOUT_S} soniyada tugamadi"
    except OSError as exc:
        return f"tarmoq testlarini ishga tushirib bo'lmadi: {exc}"

    if result.returncode != 0:
        tail = (result.stdout or result.stderr).strip().splitlines()[-3:]
        return "haqiqiy yuklash testlari yiqildi:\n  " + "\n  ".join(tail)
    return None


async def check_yt_dlp_version() -> tuple[str | None, str | None]:
    """PyPI bilan solishtiradi. `(muammo, izoh)` qaytaradi."""
    try:
        from yt_dlp.version import __version__ as installed
    except ImportError:
        return "yt-dlp o'rnatilmagan", None

    try:
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_S)
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.get(PYPI_URL) as response,
        ):
            response.raise_for_status()
            payload = await response.json()
        latest = str(payload["info"]["version"])
    except Exception as exc:  # tarmoq muammosi tekshiruvni yiqitmasin
        return None, f"PyPI'ga ulanib bo'lmadi: {exc}"

    if is_newer(latest, installed):
        return (
            f"yt-dlp eskirgan: o'rnatilgan {installed}, PyPI'da {latest}. "
            "requirements.txt da ko'taring va CI dan o'tkazing.",
            None,
        )
    return None, f"yt-dlp dolzarb ({installed})"


def check_service() -> str | None:
    """`tezsaver` servisi ishlab turganini tekshiradi."""
    try:
        result = subprocess.run(
            ["/usr/bin/systemctl", "is-active", "tezsaver.service"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"servis holatini o'qib bo'lmadi: {exc}"

    state = result.stdout.strip()
    if state == "active":
        return None
    if state == "inactive":
        # Hali ishga tushirilmagan bo'lishi mumkin — muammo emas, izoh.
        return None
    return f"tezsaver servisi holati: {state}"


async def notify(settings: BootstrapSettings, text: str) -> None:
    """Adminlarga xabar yuboradi. Xato yuz bersa tekshiruvni yiqitmaydi."""
    if not settings.BOOTSTRAP_ADMIN_IDS:
        logger.warning("Admin ID yo'q — xabar yuborilmadi")
        return

    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties

    bot = Bot(
        token=settings.BOT_TOKEN.get_secret_value(),
        default=DefaultBotProperties(parse_mode=None),
    )
    try:
        for admin_id in settings.BOOTSTRAP_ADMIN_IDS:
            try:
                await bot.send_message(chat_id=admin_id, text=text)
            except Exception as exc:
                logger.warning("Adminga ({}) xabar yetmadi: {}", admin_id, exc)
    finally:
        await bot.session.close()


async def main() -> int:
    health = Health()

    if problem := check_network_tests():
        health.problems.append(problem)

    version_problem, version_note = await check_yt_dlp_version()
    if version_problem:
        health.problems.append(version_problem)
    if version_note:
        health.notes.append(version_note)

    if problem := check_service():
        health.problems.append(problem)

    report = build_report(health)
    print(report)

    try:
        settings = BootstrapSettings()
    except Exception as exc:
        logger.warning("Sozlamalar o'qilmadi, xabar yuborilmaydi: {}", type(exc).__name__)
        return 0 if health.healthy else 1

    # Muammo bo'lmasa bezovta qilmaymiz — kunlik "hammasi joyida" xabari
    # bir haftada e'tibordan qoladi.
    if not health.healthy:
        await notify(settings, report)

    return 0 if health.healthy else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
