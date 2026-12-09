"""Router ro'yxatdan o'tish tartibi o'zgarmasligini tekshiradi.

aiogram'da birinchi mos keladigan handler javob beradi, shuning uchun
`include_router` tartibi xatti-harakatning bir qismi. L3 ko'chirishlarida
modullar yangi joyga o'tdi; tartib esa bir xil qolishi shart.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

pytestmark = pytest.mark.unit

MAIN = pathlib.Path(__file__).resolve().parents[2] / "app" / "main.py"

#: `app/main.py` dagi `include_router` tartibi L3 ko'chirishdan oldin (ffeae3b).
#: O'zgartirish kerak bo'lsa, bu ro'yxat va handler ustunligi birga ko'rib chiqilsin.
EXPECTED_ORDER = [
    "errors",
    "admin",
    "payments",
    "sponsors",
    "broadcast",
    "common",
    "user_settings",
    "download",
    "inline",
]


def _router_order(source: str) -> list[str]:
    tree = ast.parse(source)
    order: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "include_router"):
            continue
        if not node.args or not isinstance(node.args[0], ast.Call):
            continue
        builder = node.args[0].func
        if (
            isinstance(builder, ast.Attribute)
            and builder.attr == "build_router"
            and isinstance(builder.value, ast.Name)
        ):
            order.append(builder.value.id)
    return order


def test_router_registration_order_is_unchanged() -> None:
    order = _router_order(MAIN.read_text(encoding="utf-8"))
    assert order, "main.py da include_router chaqiruvlari topilmadi"
    assert order == EXPECTED_ORDER
