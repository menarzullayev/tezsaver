# 10 — Operations

## Muhit

**Hozircha lokal** — `nsn-pc` da ishlab chiqish va sinov. Deployment qarori
real yuk o'lchangandan keyin qabul qilinadi.

Mavjud variantlar (keyinroq): `hsm.sammu.uz` (vectorguard bilan bo'lishish)
yoki media uchun alohida VPS.

## Majburiy monitoring (ADR-006 talabi)

Fallback yo'qligi sababli ekstraktor buzilishi botni to'xtatadi. Shuning uchun:

| # | Tekshiruv | Chastota | Harakat |
|---|---|---|---|
| 1 | Smoke-test: har platformadan 1 ta havola | kunlik | yiqilsa — darhol ogohlantirish |
| 2 | `yt-dlp` yangi versiyasi | kunlik | avtomatik yangilash + smoke-test |
| 3 | `impersonate` target'lar soni > 0 | deploy'da | 0 bo'lsa — Instagram/TikTok o'lik |
| 4 | Kesh hit nisbati | doimiy | keskin tushsa — kesh buzilgan |
| 5 | Navbat uzunligi | doimiy | o'ssa — worker qo'shish |
| 6 | Disk (yuklab olingan fayllar) | doimiy | tozalash siyosati kerak |

### 3-band uchun tayyor tekshiruv

```python
from yt_dlp import YoutubeDL
with YoutubeDL({"quiet": True}) as ydl:
    n = len(ydl._get_available_impersonate_targets())
assert n > 0, "curl-cffi yo'q — Instagram/TikTok ishlamaydi"
```

2026-09-04 holatiga: **31 ta target** mavjud.

## Zaxira

* MySQL — kunlik dump. Eng qimmatlisi `MediaCache`: yo'qolsa barcha
  yuklashlar noldan qayta bajariladi.
* `.env` — hech qachon repozitoriyaga tushmasin (CI da tekshiriladi).

## Sifat darvozalari

Har o'zgarishdan keyin:

```bash
.venv/bin/ruff format --check . && .venv/bin/ruff check . && .venv/bin/mypy && .venv/bin/pytest -q
```

CI: Python 3.11 va 3.12, `.env` sizib chiqmaganini tekshirish.
