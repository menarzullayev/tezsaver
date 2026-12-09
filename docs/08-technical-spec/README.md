# 08 — Technical Specification

## Stek

| Qatlam | Tanlov | Holat |
|---|---|---|
| Bot freymvorki | `aiogram` 3.31 | ✅ o'rnatilgan |
| Baza | MySQL + SQLAlchemy 2 (async) + Alembic | ✅ sozlangan |
| Async drayver | `asyncmy` (MySQL), `asyncpg` (PostgreSQL) | ✅ |
| Sync drayver | yo'q: Alembic asinxron (0008.43) | ✅ |
| Navbat / FSM / rate-limit | **Redis** + **`arq`** (ADR-016) | ⬜ qo'shilishi kerak |
| Ekstraktor | `yt-dlp[curl-cffi]` | ✅ o'rnatilgan, 31 impersonate target |
| Media | `ffmpeg` (trim, mux) | ⬜ tizimda tekshirilishi kerak |
| Log | `structlog` (stdout JSON, `LOG_FORMAT`) | ✅ |
| i18n | `aiogram.utils.i18n` + gettext (uz/ru/en) | ⬜ |
| Katta fayl | **`telegram-bot-api`** (docker, lokal) | ⬜ ADR-004 |
| Mini App | v2 (tarix UI, mijoz kabineti) | ⬜ kechiktirildi |

## Qo'shilishi kerak bo'lgan bog'liqliklar

```
redis
arq            # ADR-016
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

## Muhit holati (2026-09-04, nsn-pc da tekshirildi)

```
ffmpeg          6.1.1        ✅ mavjud
mysql client                 ✅ mavjud
redis-server                 ❌ O'RNATILMAGAN
telegram-bot-api             ❌ o'rnatilmagan (docker)
disk /          94% band, 24 GB bo'sh (2026-09-08)
```

## Tashqi to'lov sahifasi

`bugvector.uz` zonasida, **ikki darajali** subdomen — masalan
`tezsaver-pay.bugvector.uz`.

> **Cheklov:** Cloudflare Universal SSL faqat `*.bugvector.uz` ni qoplaydi.
> `pay.tezsaver.bugvector.uz` kabi uch darajali nom sertifikatsiz qoladi
> (Advanced Certificate Manager talab qilinadi). Shuning uchun nom bitta
> darajada bo'lishi shart.

Cloudflare tunnel orqali ichki xizmatga ulanadi.

## Limitlar (ADR-018)

Konfiguratsiyadan olinadi:

```
FREE_DAILY_LIMIT      = N          # kunlik yuklash
FREE_CONCURRENT_JOBS  = 1          # parallel vazifa
PRO_DAILY_LIMIT       = 0          # 0 = limitsiz
```

Hisoblash Redis'da (kunlik kalit, TTL 24s), bazaga yozilmaydi.

## Ochiq texnik savollar

1. PRO narxi (Stars / so'm) — konfiguratsiyadan olinadi, ishga tushishdan
   oldin belgilanadi
2. Homiy slot muddati `N` va narxi
3. Bepul kunlik limit `N` ning aniq qiymati
4. P2P chek surati qanday saqlanadi va qancha muddat turadi?
