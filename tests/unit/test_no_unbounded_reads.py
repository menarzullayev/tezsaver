"""Chegarasiz o'qish — kod bazasidagi takrorlanuvchi nuqson.

2026-09-10 miqyos o'lchovida **bir ildizdan uchta** nuqson chiqdi, va
uchalasi ham bir xil shaklda edi: butun natijani xotiraga yig'ish.

* `len(audience())` — auditoriya sonini ko'rsatish uchun 9.4M `User`
  obyektini tortardi: o'lchandi, 2M lik segmentda 152 s va 6.1 GB.
* `export_csv()` — kampaniya hisobotini `io.StringIO` da qurardi: 1M
  yetkazish yozuvida +429 MB.
* `history()` ning oynasi chegarasiz ikkilanardi — takror ko'p bo'lsa
  butun tarixni o'qirdi.

Ular alohida-alohida tuzatildi, lekin naqsh qaytib kelaverdi (uchinchisi
birinchi ikkisini tuzatgan kunning o'zida yozildi). Shu sababli qoida
CI'ga chiqarildi: foydalanuvchi soniga qarab o'sadigan jadvaldan
`LIMIT`siz o'qigan har bir joy shu yerda sababi bilan ro'yxatga olinishi
kerak.

Tekshiruv funksiya darajasida ishlaydi: `.all()` chaqirgan funksiyada
`.limit(...)` ham bo'lishi kutiladi. Bu yaqinlashish — `LIMIT` boshqa
o'zgaruvchi orqali qo'yilishi mumkin (`stmt = stmt.limit(n)`), shuning
uchun aniq zanjir emas, funksiya qidiriladi.
"""

from __future__ import annotations

import ast

import pytest

from app.config.settings import BASE_DIR

pytestmark = pytest.mark.unit

#: `LIMIT`siz o'qishga ruxsat berilgan joylar. Kalit — `modul.funksiya`.
#:
#: Yangi yozuv qo'shsangiz SABABINI ham yozing va u "jadval kichik"
#: shaklida bo'lsin: ya'ni qatorlar soni foydalanuvchilar soniga
#: **bog'liq emas**. Aks holda bu ro'yxat tuzatilmagan nuqsonlarning
#: yashirinish joyiga aylanadi.
ALLOWED_UNBOUNDED: dict[str, str] = {
    # --- Sozlamalar va homiylik: qatorlar soni slotlar/kanallar bilan
    #     chegaralangan, foydalanuvchilar soniga bog'liq emas.
    "settings_service._load": "settings jadvali reyestr hajmida — 80 qator",
    "gate_service.is_known_chat": "faol homiy kanallari — `gate.slots` bilan chegaralangan",
    "gate_service.active_channels": "gate ekranidagi kanallar — `gate.slots` bilan chegaralangan",
    "gate_service.mark_left": "bitta foydalanuvchining bitta kanaldagi hodisalari",
    "sponsor_service.list_sponsors": "homiylar — o'nlab, foydalanuvchilarga bog'liq emas",
    "sponsor_service.refresh_statuses": "joylashuvlar — slotlar soni",
    "sponsor_service.sweep_expired": "faol joylashuvlar — slotlar soni",
    "sponsor_service.list_placements": "joylashuvlar hisoboti — slotlar soni",
    # --- Bitta foydalanuvchi yoki bitta media doirasidagi o'qishlar.
    "user_service.revoke_pro": "bitta foydalanuvchining faol obunasi",
    "cache_service.lookup_group": "karusel elementlari — bitta postda o'nlab",
    "cache_service.invalidate": "bitta media uchun sifat variantlari",
    "download_service.history_titles": "sarlavhalar bitta sahifadagi qatorlar uchun",
    # --- Guruhlangan yig'malar: natija qatorlari emas, guruhlar soni.
    "user_service.language_counts": "til bo'yicha guruhlangan — katalogdagi tillar soni",
    # --- Ataylab chegarasiz.
    "segment.audience_query": (
        "faqat testlar uchun qoldirilgan; ishlab chiqarishda "
        "`audience_size()` yoki `audience_page()` ishlatiladi va "
        "docstring'ida o'lchangan narxi yozilgan"
    ),
}


def _reads_without_limit() -> dict[str, str]:
    """`.all()` chaqirgan, lekin `.limit(...)` ishlatmagan funksiyalar."""
    offenders: dict[str, str] = {}
    for path in (BASE_DIR / "app").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
                continue
            calls = {
                child.func.attr
                for child in ast.walk(node)
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
            }
            if "all" in calls and "limit" not in calls:
                offenders[f"{path.stem}.{node.name}"] = str(path.relative_to(BASE_DIR))
    return offenders


class TestUnboundedReads:
    def test_every_unbounded_read_is_justified(self) -> None:
        found = _reads_without_limit()
        unexplained = {
            name: where for name, where in found.items() if name not in ALLOWED_UNBOUNDED
        }
        assert not unexplained, (
            "Chegarasiz o'qish qo'shildi. `LIMIT` qo'ying yoki jadval "
            "foydalanuvchilar soniga bog'liq emasligini "
            f"`ALLOWED_UNBOUNDED` da izohlang: {unexplained}"
        )

    def test_the_allowlist_has_no_stale_entries(self) -> None:
        """Tuzatilgan joy ro'yxatda qolmasin — u yangi nuqsonni yashiradi."""
        found = _reads_without_limit()
        stale = sorted(set(ALLOWED_UNBOUNDED) - set(found))
        assert not stale, f"Bu joylar endi chegaralangan, ro'yxatdan olib tashlang: {stale}"

    def test_every_reason_is_written_down(self) -> None:
        empty = sorted(name for name, reason in ALLOWED_UNBOUNDED.items() if not reason.strip())
        assert not empty, f"Sababsiz yozuvlar: {empty}"
