"""Reyestrdagi har bir sozlama koddan haqiqatan o'qilishi kerak.

2026-09-09 da tekshirildi: 77 sozlamadan **oltitasi** hech qayerdan
o'qilmasdi. Admin ularni panelda o'zgartira olardi va hech narsa
bo'lmasdi. Ikkitasi hatto izohlarda ishlayotgandek tilga olingan edi
(`worker.py` va `media_tools.py`), ya'ni izohlar yolg'on gapirardi.

Tekshiruv QO'SHTIRNOQ bo'yicha ishlaydi: kalit `"..."` yoki `'...'`
ichida uchrashi kerak. Izohdagi yoki docstring'dagi eslatma "o'qilgan"
deb hisoblanmaydi — aynan shu farq o'sha oltitasini oshkor qildi.
"""

from __future__ import annotations

import ast

import pytest

from app.modules.settings.domain.registry import REGISTRY
from app.shared.config.settings import BASE_DIR

pytestmark = pytest.mark.unit

#: Ataylab hali ulanmagan kalitlar. Bo'sh bo'lishi eng yaxshi holat;
#: yozuv qo'shsangiz SABABINI ham yozing, aks holda bu ro'yxat
#: tuzatilmagan xatolarning yashirinish joyiga aylanadi.
ALLOWED_UNUSED: dict[str, str] = {}


def _string_literals() -> set[str]:
    """`app/` dagi barcha satr literallari (izohlar va docstring'larsiz).

    AST orqali: oddiy `grep` izohdagi eslatmani ham topardi va o'lik
    sozlama ishlatilayotgandek ko'rinardi.
    """
    found: set[str] = set()
    for path in (BASE_DIR / "app").rglob("*.py"):
        if path.name == "registry.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        docstrings = {
            node.body[0].value
            for node in ast.walk(tree)
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node not in docstrings:
                    found.add(node.value)
    return found


class TestEverySettingIsRead:
    def test_no_dead_settings(self) -> None:
        literals = _string_literals()
        dead = sorted(key for key in REGISTRY if key not in literals and key not in ALLOWED_UNUSED)
        assert not dead, (
            f"Bu sozlamalarni hech kim o'qimaydi: {dead}. "
            "Ularni ulang, reyestrdan olib tashlang yoki sabab bilan "
            "`ALLOWED_UNUSED` ga qo'shing."
        )

    def test_allowlist_entries_still_exist(self) -> None:
        """Ruxsat ro'yxati reyestrdan chiqib ketgan kalitlarni saqlamasin."""
        stale = sorted(set(ALLOWED_UNUSED) - set(REGISTRY))
        assert not stale, f"`ALLOWED_UNUSED` da reyestrda yo'q kalitlar: {stale}"

    def test_the_check_can_actually_fail(self) -> None:
        """Tekshiruvning o'zi ishlashiga ishonch.

        Hech qachon yozilmagan kalit `literals` ichida bo'lmasligi kerak —
        aks holda test har doim yashil bo'lardi va hech narsani himoya
        qilmasdi.
        """
        assert "bunday.sozlama.yoq.va.hech.qachon.bolmaydi" not in _string_literals()
