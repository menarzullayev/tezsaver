# TezSaver — umumlashtirilgan feature list

Asos: 17 ta raqobatchi botning end-to-end sinovi (`bot-testlari.md`) va
platforma tadqiqoti (`docs/professional-bot-arxitekturasi.md`).

Har bir band **qayerdan kelgani** bilan belgilangan:
`[o'lchandi]` — sinovda bevosita kuzatilgan · `[tadqiqot]` — hujjatdan ·
`[bo'shliq]` — hech kimda yo'q, imkoniyat.

---

## P0 — MVP: busiz bozorga chiqib bo'lmaydi

### Yuklash yadrosi

| # | Feature | Izoh |
|---|---|---|
| 1 | Havoladan avtomatik platforma aniqlash | Barcha ishlaydigan botlar `/start` talab qilmaydi — havolaning o'zi buyruq `[o'lchandi]` |
| 2 | Instagram (reel, post, foto) | 17 botdan 12 tasi shu bilan boshlaydi `[o'lchandi]` |
| 3 | TikTok (watermark'siz) | `[o'lchandi]` |
| 4 | YouTube video + MP3 | `[o'lchandi]` |
| 5 | `yt-dlp[curl-cffi]` impersonation | Usiz Instagram/TikTok **ishlamaydi** — 0 target `[tadqiqot]` |
| 6 | Progress indikatori | Uzoq yuklashlarda `send_chat_action` |

### `file_id` keshi — eng katta samara

| # | Feature | Izoh |
|---|---|---|
| 7 | `(platforma, media_id, sifat) → file_id` jadvali | Raqobatchilar 2 kun oldingi faylni ~1s da qaytardi `[o'lchandi]` |
| 8 | Kesh hit'da yt-dlp umuman ishga tushmasin | Disk, CPU va 50 MB limiti chetlab o'tiladi `[tadqiqot]` |
| 9 | Kesh metrikasi (hit/miss nisbati) | Iqtisodiyot shunga bog'liq |

**Nega P0:** `@MixSaverBot` va `@TopSaverBot` **aynan bitta faylni** ulashadi
(`file_unique_id` bir xil). Kesh bu bozorda ixtiyoriy emas — asosiy raqobat
qurolidir.

### Xatolar va chegaralar

| # | Feature | Izoh |
|---|---|---|
| 10 | Aniq xato xabarlari | "Video topilmadi" ≠ "Yopiq akkaunt" ≠ "Juda katta" |
| 11 | Har foydalanuvchi uchun throttling | `@download_it_bot`: 0.5% foydalanuvchi 20% yukni bergan `[tadqiqot]` |
| 12 | Katta fayl strategiyasi | Quyida "Arxitektura qarorlari" ga qarang |

---

## P1 — Raqobatda ajralib turish

### Sifat tanlash (eng kuchli differentsiator)

| # | Feature | Izoh |
|---|---|---|
| 13 | **Yuklashdan oldin hajmni ko'rsatish** | `@Gozilla_bot`: `720p - 19.8MB` `[o'lchandi]` |
| 14 | Video metadata kartasi | Sarlavha, ko'rishlar, muallif, davomiylik `[o'lchandi]` |
| 15 | 360p → 1080p oralig'i + audio | `[o'lchandi]` |

### Yuklashdan keyingi amallar

| # | Feature | Manba |
|---|---|---|
| 16 | Videodan audio ajratish (tugma) | `@Saqlabot` `SEARCH_MUSIC` `[o'lchandi]` |
| 17 | Thumbnail yuklab olish | `@SaveYoutubeBot` `[o'lchandi]` |
| 18 | **Video kesish (trim)** | Faqat `@SaveYoutubeBot` da bor `[o'lchandi]` |

### Musiqa

| # | Feature | Izoh |
|---|---|---|
| 19 | Matn bo'yicha qidiruv → top-10 + sahifalash | `@utezbot` naqshi `[o'lchandi]` |
| 20 | Shazam (audio/video → trek nomi) | Ko'p botda e'lon qilingan |
| 21 | ID3 teglar va albom rasmi | `[bo'shliq]` — hech kimda ko'rmadim |

### Kirish nuqtalari

| # | Feature | Izoh |
|---|---|---|
| 22 | Inline rejim (`@tezsaver <havola>`) | 6 botda yoqilgan `[o'lchandi]` |
| 23 | Guruhda ishlash | `@Saqlabot`, `@tiktockbot` `[o'lchandi]` |
| 24 | Telegram Business ulanishi | 3 botda `can_connect_to_business` `[o'lchandi]` |

---

## P2 — Hech kimda yo'q (haqiqiy imkoniyat)

| # | Feature | Nega bo'shliq |
|---|---|---|
| 25 | **Yuklashlar tarixi va qayta yuklash** | Hech biri "oldin nima yuklaganingiz" ni ko'rsatmaydi |
| 26 | **Playlist / ko'p havola** | Bittada faqat bitta havola |
| 27 | **Subtitr yuklab olish** | yt-dlp beradi, hech kim taklif qilmaydi |
| 28 | **Instagram karusel — barcha rasm** | Sinalganlar faqat birinchisini oladi |
| 29 | **Sifat eslab qolinishi** | Har safar qaytadan tanlash kerak |
| 30 | **O'zbek tili birinchi o'ringa** | Ko'pchiligi rus/kirill aralash |
| 31 | Rejalashtirilgan/kuzatuv yuklash | Kanal yangilansa avtomatik |

---

## Anti-naqshlar — bularni QILMASLIK kerak

| # | Anti-naqsh | Kimda ko'rildi |
|---|---|---|
| A1 | **Kontent ichiga kazino/VPN reklamasi** | `@ttsavebot`, `@TopSaverBot` `[o'lchandi]` |
| A2 | **Gate'da so'rovni yo'qotish** | `@YuklaydiBot` — `s_check:ig:NULL` `[o'lchandi]` |
| A3 | Majburiy obuna birinchi tajribada | 6 bot; foydalanuvchi darhol ketadi |
| A4 | Boshqa botga yo'naltirish | `@tele_story_bot` `[o'lchandi]` |
| A5 | Video o'rniga reklama birinchi | `@TopSaverBot` `[o'lchandi]` |
| A6 | Raqamli xizmatni Click/Payme orqali sotish | Telegram siyosati `[tadqiqot]` |

**A2 muhim:** agar gate qo'yilsa ham, `@tisavebot` kabi kutilayotgan so'rovni
callback'da saqlash shart (`VERIFY:instagram:DcyToM_IdCv`).

---

## Arxitektura qarorlari (sinovdan kelib chiqqan)

### 50 MB muammosi — uchta yechim ko'rildi

| Yechim | Kim ishlatadi | Baho |
|---|---|---|
| `file_id` keshi | `@MixSaverBot`, `@TopSaverBot`, `@Saqlabot` | ✅ Har doim kerak |
| **Mini App orqali** | `@SaveYoutubeBot` (144p/240p/1080p) | ✅ Serversiz, arzon |
| Lokal Bot API server | `@Gozilla_bot` (92.9 MB) ehtimol | 🔶 Infratuzilma qimmat |

`@SaveYoutubeBot` yondashuvi eng oqilona: kichik sifatlar `callback_data`
bilan bot orqali, katta fayllar `t.me/<bot>/main?startapp=p_v_1080p__<id>`
Mini App orqali.

### Ekstraktor

| Variant | Kim | Baho |
|---|---|---|
| O'z `yt-dlp` | `@Gozilla_bot` (itag ko'rinadi) | ✅ Nazorat, lekin qo'llab-quvvatlash kerak |
| Tashqi API | `@Saqlabot` (`SaveVid_Net_`) | 🔶 Arzon start, bog'liqlik xavfi |

`yt-dlp` ni tanlaymiz, lekin fallback sifatida tashqi API — chunki
Instagram/TikTok ekstraktorlari tez-tez buziladi.

### Monetizatsiya

Telegram raqamli xizmat uchun **faqat Stars** ni talab qiladi `[tadqiqot]`.
Hozirgi `CLICK_SECRET_KEY` / `PAYME_SECRET_KEY` / `PRO_ACCOUNT_PRICE = 2.99 USD`
sozlamalari shu sababli qayta ko'rib chiqilishi kerak.

Raqobatchilarda ko'rilgan modellar:
1. Majburiy obuna (6 bot) — foydalanuvchi soni uchun, pul emas
2. Reklama broadcast (`@ttsavebot`) — daromad, lekin brendni buzadi
3. O'z bot oilasini targ'ib qilish (`@download_it_bot`) — eng toza
4. Premium trial (`@download_it_bot`) — Stars bilan mos keladi

---

## Ochiq savollar (keyingi bosqich uchun)

1. Majburiy obuna bo'ladimi? Agar ha — nechta kanal va qachon?
2. Bepul/PRO chegarasi qayerda: sifat, hajm, kunlik limit yoki tezlik?
3. Mini App qilamizmi (katta fayllar + tarix uchun) yoki sof bot?
4. O'z yt-dlp'mi yoki tashqi API bilan boshlaymizmi?
5. Musiqa/Shazam MVP ichidami yoki keyingi bosqichda?
6. Til: faqat o'zbek, yoki o'zbek + rus + ingliz?
