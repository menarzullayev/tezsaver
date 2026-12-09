"""`/start` ekrani matnini yig'ish.

Raqobatchi tahlilidan olingan bloklar (ijtimoiy isbot, inline maslahat,
PRO taklifi) shu yerda birlashtiriladi — handler va til tanlash bir xil
ko'rinishni oladi.

Ataylab qoldirilmagan: foydalanuvchining raqamli ID'si (unga kerak emas va
rolni oshkor qiladi) va "tez orada" ro'yxati (qurilmagan narsani va'da
qilmaymiz).
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.modules.settings.domain.registry import PLATFORM_ICON_FALLBACK, PLATFORM_LABELS
from app.modules.users.infrastructure.model import User
from app.shared.core.container import Container
from app.shared.i18n.translator import BoundTranslator


async def start_greeting_kwargs(
    container: Container,
    user: User,
    t: BoundTranslator,
    *,
    is_pro: bool,
    is_admin: bool,
) -> dict[str, str]:
    """`start.greeting` shabloni uchun maydonlar."""
    demo_url = (await container.settings.get_str("ui.demo_url")).strip()
    platforms = await platform_labels(container, t)

    # Kichik raqam ijtimoiy isbot emas: "16 fayl" bot ishlatilmasligini
    # aytadi. Chegaradan oshgandagina ko'rsatiladi.
    stats = await container.cache.stats()
    threshold = await container.settings.get_int("ui.social_proof_min")
    social = ""
    if stats.entries >= threshold > 0:
        social = t(
            "start.social_proof",
            entries=_format_count(stats.entries),
            hits=_format_count(stats.hits),
        )

    bot = container.bootstrap.BOT_USERNAME
    inline_hint = t("start.inline_hint", bot=bot)

    music = t("start.music_teaser")
    pro_pitch = "" if is_pro else t("start.pro_pitch")

    return {
        "name": user.full_name or "",
        "demo_url": demo_url or "https://youtu.be/…",
        "platforms": platforms,
        "extras": _join_blocks(social, inline_hint, music, pro_pitch),
        "status": await status_line(container, user, t),
    }


def _format_count(value: int) -> str:
    """Katta sonlarni qisqa ko'rinishga (1.2K, 3.4M)."""
    if value >= 1_000_000:
        text = f"{value / 1_000_000:.1f}M"
    elif value >= 1_000:
        text = f"{value / 1_000:.1f}K"
    else:
        return str(value)
    return text.replace(".0M", "M").replace(".0K", "K")


async def status_line(container: Container, user: User, t: BoundTranslator) -> str:
    """Foydalanuvchi limiti, PRO muddati yoki taklif bonusi."""
    subscription = await container.users.active_subscription(user.id)
    if subscription is not None:
        expires = subscription.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return t("start.status_pro", days=max((expires - datetime.now(UTC)).days, 0))

    status = await container.limits.status(user.id, is_pro=False)
    if status.daily_limit <= 0:
        line = t("start.status_free_unlimited")
    else:
        line = t(
            "start.status_free",
            used=min(status.daily_used, status.daily_limit),
            limit=status.daily_limit,
        )

    invited = await container.users.referral_count(user.id)
    if invited:
        bonus = await container.settings.get_int("limits.referral_bonus_downloads")
        cap = await container.settings.get_int("limits.referral_bonus_cap")
        line += t("start.status_bonus", bonus=min(invited * bonus, cap))
    return line


async def _platform_icons(container: Container) -> dict[str, str]:
    """`platforma -> <tg-emoji>` bo'lagi.

    ID matnga to'g'ridan-to'g'ri yoziladi, `custom_emoji` seed'i orqali emas:
    seed `alt -> ID` bo'yicha kalitlanadi, logolar esa alt'ni baham ko'radi
    (to'rtta logo bir xil 🪪). Teglangan bo'lakni `decorate()` tegmay
    o'tkazadi.
    """
    icons: dict[str, str] = {}
    for entry in await container.settings.get_list("ui.platform_icons"):
        code, _, emoji_id = str(entry).partition(":")
        code, emoji_id = code.strip(), emoji_id.strip()
        fallback = PLATFORM_ICON_FALLBACK.get(code)
        if code and emoji_id and fallback:
            icons[code] = f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji> '
    return icons


async def platform_labels(
    container: Container, t: BoundTranslator | None = None, *, icons: bool = False
) -> str:
    """Yoqilgan platformalar ro'yxati.

    `icons` ATAYLAB ixtiyoriy va standart o'chiq: ikonka `<tg-emoji>` tegi
    bo'lib matnga tushadi, ya'ni xabar `parse_mode="HTML"` bilan
    yuborilishi SHART. Xato xabarlari (`_set_notice`) parse_mode'siz
    ketadi — u yerda teg qo'yilsa foydalanuvchi tegning o'zini o'qirdi.
    """
    enabled = [str(code) for code in await container.settings.get_list("platforms.enabled")]
    if t is None:
        marks = await _platform_icons(container) if icons else {}
        return ", ".join(marks.get(code, "") + PLATFORM_LABELS.get(code, code) for code in enabled)

    icon_map = await _platform_icons(container)
    lines = []
    for code in enabled:
        icon = icon_map.get(code, "")
        name = PLATFORM_LABELS.get(code, code)
        detail = t(f"platform.{code}")
        head = f"• {icon}<b>{name}</b>"
        lines.append(f"{head} — {detail}" if detail != f"platform.{code}" else head)
    return "\n".join(lines)


def _join_blocks(*parts: str) -> str:
    return "\n".join(p.strip() for p in parts if p and p.strip())
