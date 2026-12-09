"""Xizmat metodlari foydalanuvchiga yetib borishini tekshiradi.

Bugun uch marta bir xil nuqson topildi: kod yozilgan, testlar bilan
qoplangan, lekin hech qaysi handler uni chaqirmaydi —

  * `quality_keyboard()` — yozilgan, hech qachon chaqirilmagan;
  * `re:{download_id}` — tugma bor edi, handler yo'q edi;
  * `SponsorService.report()` — faqat testlardan chaqirilardi.

Birlik testlari metodning to'g'ri ishlashini tekshiradi, lekin unga **yetib
borish mumkinligini** hech narsa tekshirmaydi. Shu bo'shliqni yopadi.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

pytestmark = pytest.mark.unit

APP = pathlib.Path(__file__).resolve().parents[2] / "app"

#: Foydalanuvchiga natija beradigan, ya'ni handler'dan chaqirilishi shart
#: bo'lgan metodlar. Ichki yordamchilar bu yerga kirmaydi.
USER_FACING = {
    "SponsorService": ["report", "list_sponsors", "rent_slot"],
    "DownloadService": ["history", "download_by_id", "execute"],
    "CacheService": ["stats"],
    "PaymentService": ["quote", "create"],
}


def _presentation_files() -> list[pathlib.Path]:
    # Bo'sh glob jim o'tib ketmasligi uchun: presentatsiya fayllari topilishi shart.
    files = [
        *(APP / "modules").rglob("presentation/*.py"),
        *(APP / "shared" / "presentation").glob("*.py"),
        *(APP / "presentation").glob("*.py"),
    ]
    assert files, "presentatsiya fayllari topilmadi — yo'l o'zgargan bo'lishi mumkin"
    return files


def _handler_source() -> str:
    # keyboards.py kiritilmaydi: tugma yaratuvchi fayl handler sifatida sanalmasin.
    paths = [p for p in _presentation_files() if p.name != "keyboards.py"]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def _keyboard_source() -> str:
    paths = [p for p in _presentation_files() if p.name == "keyboards.py"]
    assert paths, "klaviatura fayllari topilmadi"
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def _missing_prefixes(keyboards: str, handlers: str) -> list[str]:
    import re

    # `callback_data=f"xyz:..."` ko'rinishidagi prefikslar.
    prefixes = set(re.findall(r'callback_data=f?"([a-z_]+):', keyboards))
    return [p for p in sorted(prefixes) if f'"{p}:' not in handlers]


def _class_methods(class_name: str) -> set[str]:
    sources = [
        *(APP / "shared").rglob("*.py"),
        *(APP / "infrastructure").rglob("*.py"),
        *(APP / "modules").rglob("*.py"),
    ]
    assert sources, "xizmat manbalari topilmadi"
    for path in sources:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                return {
                    child.name
                    for child in node.body
                    if isinstance(child, ast.AsyncFunctionDef | ast.FunctionDef)
                }
    return set()


class TestUserFacingMethodsAreCalled:
    @pytest.mark.parametrize(
        ("service", "method"),
        [(s, m) for s, methods in USER_FACING.items() for m in methods],
    )
    def test_method_is_called_from_a_handler(self, service: str, method: str) -> None:
        assert method in _class_methods(service), (
            f"{service}.{method} umuman mavjud emas — ro'yxatni yangilang"
        )
        assert f".{method}(" in _handler_source(), (
            f"{service}.{method} hech qaysi handler'dan chaqirilmaydi — "
            f"foydalanuvchi unga yetib bora olmaydi"
        )


class TestEveryCallbackPrefixHasAHandler:
    """Klaviaturadagi har bir callback prefiksi ro'yxatdan o'tgan bo'lsin.

    `re:` tugmasi aynan shu sababdan ishlamagan edi.
    """

    def test_keyboard_prefixes_are_registered(self) -> None:
        keyboards = _keyboard_source()
        assert "callback_data=" in keyboards, "klaviaturalarda callback topilmadi"
        missing = _missing_prefixes(keyboards, _handler_source())
        assert not missing, f"handler'siz callback prefikslari: {missing}"

    def test_detects_button_without_handler(self) -> None:
        keyboard = 'InlineKeyboardButton(callback_data=f"nohandler:{x}")'
        handler = 'router.callback_query.register(h, F.data.startswith("other:"))'
        assert _missing_prefixes(keyboard, handler) == ["nohandler"]

    def test_registered_prefix_is_not_reported(self) -> None:
        keyboard = 'InlineKeyboardButton(callback_data=f"dl:{x}")'
        handler = 'router.callback_query.register(h, F.data.startswith("dl:"))'
        assert _missing_prefixes(keyboard, handler) == []
