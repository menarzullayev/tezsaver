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


def _handler_source() -> str:
    paths = [*(APP / "handlers").glob("*.py"), *(APP / "modules").rglob("presentation/*.py")]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def _class_methods(class_name: str) -> set[str]:
    for path in [*(APP / "services").glob("*.py"), *(APP / "modules").rglob("*.py")]:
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
        import re as _re

        keyboard_paths = [
            *(APP / "keyboards").glob("*.py"),
            *(APP / "modules").rglob("presentation/*.py"),
        ]
        keyboards = "\n".join(path.read_text(encoding="utf-8") for path in keyboard_paths)
        handlers = _handler_source()

        # `callback_data=f"xyz:..."` ko'rinishidagi prefikslar.
        prefixes = set(_re.findall(r'callback_data=f?"([a-z_]+):', keyboards))
        assert prefixes, "klaviaturalarda callback topilmadi"

        missing = [p for p in sorted(prefixes) if f'"{p}:' not in handlers]
        assert not missing, f"handler'siz callback prefikslari: {missing}"
