# 10 — Operations

## Muhit

**Bepul sinov davri** — `nsn-pc`.
**Ko'chish triggeri (ADR-010): birinchi homiy to'lovi.** Undan keyin
alohida serverda ishlashi shart.

2026-09-04 da tekshirildi:

```
/       366G, 88% band (44G bo'sh)   ← fayl staging + Bot API server shu yerda
/data    98G, 70% band (29G bo'sh)
ffmpeg  6.1.1              ✅
redis-server               ❌ o'rnatilishi kerak
telegram-bot-api           ❌ o'rnatilishi kerak (docker)
```

Ko'chish variantlari: `hsm.sammu.uz` (vectorguard yonida) yoki media uchun
alohida VPS. Lokal Bot API server RAM va disk talab qilgani uchun alohida
VPS ehtimoli yuqori.

## Majburiy monitoring (ADR-006 talabi)

Fallback yo'qligi sababli ekstraktor buzilishi botni to'xtatadi. Shuning uchun:

| # | Tekshiruv | Chastota | Harakat |
|---|---|---|---|
| 1 | Smoke-test: **7 platformadan** 1 tadan havola (ADR-020) | kunlik | yiqilsa — darhol ogohlantirish |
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

## Tashqi to'lov sahifasi

`tezsaver-pay.bugvector.uz` (ikki darajali subdomen — Cloudflare Universal
SSL cheklovi tufayli uch darajali nom ishlamaydi). Cloudflare tunnel orqali
ichki xizmatga ulanadi.

## Qo'lda tasdiqlash navbati (ADR-015)

P2P to'lovlar admin tomonidan qo'lda tasdiqlanadi. Talablar:

* Kutilayotgan to'lovlar admin panelda ko'rinsin
* Yangi chek kelganda adminga bildirishnoma
* Javob vaqtini kuzatish — u PRO konversiyasiga bevosita ta'sir qiladi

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
