"""Platforma yorliqlari va ikonalar: download va users birgalikda ishlatadi."""

from __future__ import annotations

from app.infrastructure.container import Container
from app.modules.settings.domain.registry import PLATFORM_ICON_FALLBACK, PLATFORM_LABELS
from app.shared.i18n.translator import BoundTranslator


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
