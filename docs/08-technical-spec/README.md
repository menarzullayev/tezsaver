# 08 — Technical Specification

## Stek

| Qatlam | Tanlov | Holat |
|---|---|---|
| Bot freymvorki | `aiogram` 3.31 | ✅ o'rnatilgan |
| Baza | MySQL + SQLAlchemy 2 (async) + Alembic | ✅ sozlangan |
| Async drayver | `aiomysql` | ✅ |
| Sync drayver (Alembic) | `PyMySQL` | ✅ |
| Navbat / FSM / rate-limit | **Redis** + `arq` (yoki Celery) | ⬜ qo'shilishi kerak |
| Ekstraktor | `yt-dlp[curl-cffi]` | ✅ o'rnatilgan, 31 impersonate target |
| Media | `ffmpeg` (trim, mux) | ⬜ tizimda tekshirilishi kerak |
| Log | `loguru` + `rich` | ✅ |
| i18n | `aiogram.utils.i18n` + gettext (uz/ru/en) | ⬜ |
| Mini App | (aniqlanmagan — v1 da hal qilinadi) | ⬜ |

## Qo'shilishi kerak bo'lgan bog'liqliklar

```
redis
arq            # yoki celery[redis]
babel          # i18n uchun
```

## `file_id` keshi — spetsifikatsiya

```
Kalit:  (platform, media_id, quality)
Qiymat: file_id, file_unique_id, size, duration, created_at, hits

Oqim:
  1. Kalit bo'yicha qidirish
  2. Topilsa  → file_id bilan darhol yuborish, hits += 1   [yt-dlp ISHLAMAYDI]
  3. Topilmasa → navbatga → worker → yt-dlp → yuborish → keshga yozish
  4. file_id yaroqsiz bo'lsa (Telegram xatosi) → yozuvni bekor qilib qayta yuklash
```

Kesh — arxitekturaning eng muhim qismi. Metrika: `hits / (hits + misses)`.

## To'lov — ikki kanal

```
Bot ichida:        Stars invoice (Telegram siyosatiga mos)
Tashqi sahifada:   Click / Payme / P2P karta
                   bot → havola → sayt → callback → Payment.status = paid
```

## yt-dlp konfiguratsiyasi

`settings.py` dagi `YTDLP_OPTIONS` qayta ko'rib chiqilishi kerak:

* `FFmpegExtractAudio` standart postprocessor'lardan **olib tashlangan**
  (har video yuklashda audio ajratib video yo'q qilinardi) — audio rejim
  chaqiruv joyida yoqiladi
* `outtmpl` validatsiyadan keyin hisoblanadi
* `impersonate` target'lari mavjud (31 ta) — Instagram/TikTok ishlaydi

## Ochiq texnik savollar

1. Mini App qaysi stekda? (Next.js / vanilla / boshqa)
2. Tashqi to'lov sahifasi qayerda hostlanadi va qaysi domenda?
3. `arq` yoki Celery — birini tanlash kerak
4. P2P karta o'tkazmasi qanday tasdiqlanadi? (chek surati + qo'lda? SMS parsing?)
