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
                    │  (SQLAlchemy)│  Sponsor, Placement, Payment
                    └──────────────┘

   telegram-bot-api (lokal, docker) ──▶ 2 GB gacha fayl
   Mini App (TMA) ──▶ v2: tarix UI, mijoz kabineti
```

## Qarorlar

### 50 MB chegarasi → lokal Bot API server (ADR-004, qayta ko'rildi)

`telegram-bot-api` o'zimiz hostlanadi → **2 GB gacha** fayl, hamma narsa
Telegram ichida qoladi.

| Holat | Yo'l |
|---|---|
| Kesh hit | `file_id` bilan darhol |
| Har qanday hajm (2 GB gacha) | lokal Bot API server orqali `send_video` |

`@SaveYoutubeBot` Mini App naqshi ko'rib chiqildi va **rad etildi**: u faylni
baribir o'z serveringizdan HTTP orqali berishni talab qiladi, ustiga frontend
loyihasi, `initData` auth, domen va SSL qo'shadi. Mini App v2 da — tarix UI
va mijoz kabineti uchun.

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
