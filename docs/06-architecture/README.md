# 06 — Architecture

## Umumiy ko'rinish

```
                    ┌──────────────┐
   Telegram  ──────▶│  aiogram bot │──── FSM/rate-limit ──▶ Redis
   (webhook)        └──────┬───────┘
                           │ job
                           ▼
                    ┌──────────────┐
                    │ Redis navbat │
                    └──────┬───────┘
                           │
                    ┌──────▼───────┐
                    │   worker(s)  │──▶ yt-dlp[curl-cffi]
                    │  (arq/celery)│──▶ ffmpeg (trim, mux)
                    └──────┬───────┘
                           │ file_id
                           ▼
                    ┌──────────────┐
                    │    MySQL     │  User, Download, MediaCache,
                    │  (SQLAlchemy)│  Sponsor, Campaign, Payment
                    └──────────────┘

   Mini App (TMA) ──▶ katta fayllar (>50 MB), tarix, mijoz kabineti (v2)
```

## Qarorlar

### 50 MB chegarasi → Bot + Mini App

| Sifat / holat | Yo'l |
|---|---|
| Kesh hit | `file_id` bilan darhol yuboriladi |
| ≤ 50 MB (360p–720p, reel, TikTok) | bot orqali |
| > 50 MB (1080p va h.k.) | **Mini App**: `t.me/<bot>/main?startapp=p_v_1080p__<id>` |

Manba: `@SaveYoutubeBot` (866k foydalanuvchi) aynan shu naqshni ishlatadi.
Lokal Bot API server kerak emas — infratuzilma xarajati tejaladi.

### Navbat → Redis + worker

yt-dlp va ffmpeg sekin va CPU talab qiladi. Bot hech qachon bloklanmasligi
kerak, shuning uchun:

* Bot faqat so'rovni qabul qiladi va navbatga qo'yadi
* Worker (arq yoki Celery) bajaradi va natijani botga qaytaradi
* Redis bir vaqtning o'zida FSM saqlash va rate-limit uchun ham ishlatiladi

### Transport → webhook

Long polling bitta token uchun bitta `getUpdates` ga ruxsat beradi
(`409 Conflict`), gorizontal kengaytirish mumkin emas.

### Ekstraktor → faqat o'z yt-dlp

`yt-dlp[curl-cffi]` — tashqi API fallback **yo'q** (ongli qaror).

> **Xavf:** Instagram/TikTok ekstraktorlari buzilganda bot ishlamay qoladi.
> Yumshatish `10-operations` da: kunlik smoke-test + yt-dlp avtoyangilanish.
