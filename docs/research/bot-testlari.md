# Raqobatchi botlar — end-to-end sinov natijalari

Sana: 2026-09-04 · Akkauntlar: `@menarzullayev`, `@NarzullayevS`
Metodika: `docs/research/botlar-inventarizatsiya.md`

Har bir botga haqiqiy havola yuborildi va javob MTProto darajasida tahlil
qilindi (fayl metama'lumotlari, `file_unique_id`, callback_data, tugmalar).

---

## Xulosa jadvali

| Bot | Foyd. | Natija | Gate | Eng muhim xususiyat |
|---|---:|---|---|---|
| `@SaveYoutubeBot` | 866k | ✅ | — | 6 sifat + MP3 + **thumbnail** + **video trim** + Mini App |
| `@Gozilla_bot` | 206k | ✅ | — | Sifat menyusi + **oldindan hisoblangan hajmlar** + itag |
| `@utezbot` | 219k | ✅ | — | Musiqa qidiruv: top-10 + sahifalash |
| `@eshitbot` | 167k | ✅ | — | `@utezbot` bilan **bir xil kod** |
| `@TopSaverBot` | 1.08M | ✅ | — | Video + reklama; **umumiy kesh** |
| `@MixSaverBot` | 79k | ✅ | — | **`@TopSaverBot` bilan bir xil fayl** |
| `@Saqlabot` | 209k | ✅ | — | savevid.net; audio ajratish tugmasi; guruh |
| `@tiktockbot` | 19k | ✅ | — | **Jonli yuklash** (kesh emas), HEVC |
| `@ttsavebot` | — | ✅ | — | Ishlaydi, lekin reklama juda ko'p |
| `@download_it_bot` | 215k | 🔞 | 18+ | **Inline rejim**, VK/Yandex/OK, Twitter Spaces |
| `@tisavebot` | 43k | 🔒 | 2 kanal | Callback **kontekstni saqlaydi** |
| `@Tele_Save_Bot` | 255k | 🔒 | 2 kanal | `@tisavebot` bilan bir xil kod |
| `@YTfinderbot` | 87k | 🔒 | 2 kanal | Xuddi shu oila |
| `@YuklaydiBot` | 588k | 🔒 | 1 kanal | Callback **kontekstni yo'qotadi** (`NULL`) |
| `@vedioyuklarobot` | — | 🔒 | homiy kanal | `check_subscription` |
| `@wsavebot` | 79k | 🔒 | mini-app | Obuna `@linknibot` mini-app orqali |
| `@tele_story_bot` | 99k | ↪️ | — | Instagram uchun alohida botga yo'naltiradi |

✅ ishladi · 🔒 majburiy obuna · 🔞 yosh chegarasi · ↪️ boshqa botga yo'naltirdi

**Sinovdan o'tmagan (9 ta):** `@MuzikalarBot`, `@TinglaBot`, `@Mixvk_bot`,
`@Vkmbot_musikbot`, `@youtube_tube_download_save_bot`, `@Buddy_music_bot`,
`@Music_to_you_bot`, `@vkmusic_bot`, `@kuynavobot` — barchasi musiqa/Shazam
toifasi, sinalgan `@utezbot`/`@eshitbot` bilan bir xil naqshni takrorlaydi.

---

## 1. `@SaveYoutubeBot` — eng boy funksionallik

YouTube havolasiga javoban:

```
📹 Rick Astley - Never Gonna Give You Up →
👤 #Rick_Astley →

🚀  144p:  5MB     🚀  480p: 11MB
🚀  240p:  6MB     🚀  720p: 19MB
🚀  360p:  8MB     🚀 1080p: 79MB
```

**Tugmalar:** 6 ta sifat · `🔉 MP3` · `🖼 Превью` · `✂️ Обрезка` · kanalga o'tish

**Strategik jihatdan eng muhim detal** — yuklash ikki xil yo'l bilan boradi:

| Sifat | Mexanizm |
|---|---|
| 360p, 480p, 720p, MP3, thumbnail, trim | `callback_data` (odatiy bot) |
| **144p, 240p, 1080p** | **Mini App**: `t.me/saveyoutubebot/main?startapp=p_v_1080p__dQw4w9WgXcQ` |

1080p = 79 MB > 50 MB Bot API chegarasi. Ular buni **lokal Bot API serverisiz**,
Mini App orqali hal qilgan. Bu bizning arxitektura hujjatidagi "50 MB muammosi"
uchun uchinchi yechim (birinchisi — `file_id` kesh, ikkinchisi — lokal API server).

`callback_data` da `\f` (0x0C) prefiksi marshrutlash uchun ishlatilgan:
`\fmedia|dQw4w9WgXcQ|720p`, `\fthumb|...`, `\fvideo_crop|...`.

Kanal ko'rish: `?startapp=c_UCuAXFkgsw1L7xaCfnd5JJOw` — YouTube kanal ID'si
mini-app'ga uzatiladi. Inline rejim ham bor: "Поиск на YouTube ...".

## 2. `@Gozilla_bot` — eng toza sifat tanlash

```
Rick Astley - Never Gonna Give You Up
👁 1117.4M  👍 12.9M  📥 24.10.2009  👤 Rick Astley  🕒 03:32

🔸📹360p  -  8.8MB     callback: dw 61c366a034220cb369135076 134
🔸📹480p  - 11.8MB                                          135
🔸📹720p  - 19.8MB                                          136
🔸📹1080p - 92.9MB                                          137
🔸🔉Audio -  3.2MB                                          140
```

* Hajmlar **yuklashdan oldin** aniq ko'rsatilgan (0.1 MB aniqlikda).
* `callback_data` = `dw <MongoDB ObjectId> <YouTube itag>`. 134/135/136/137 —
  standart DASH video-only itag'lar, 140 — AAC audio. Demak: metama'lumot
  MongoDB'da keshlanadi, video+audio **ffmpeg bilan mux** qilinadi.
* `is_business_bot: true` — Telegram Business akkauntiga ulanadi.

## 3. `@utezbot` / `@eshitbot` — musiqa qidiruvi

Matn so'rovi → YouTube'dan top-10, davomiyligi bilan:

```
1. Rick Astley - Never Gonna Give You Up (4K Remaster)  3:34
...
[1][2][3][4][5]
[6][7][8][9][10]
[⬅️][❌][➡️]
```

`callback_data`: `TRACK:dQw4w9WgXcQ` (YouTube video ID), `PAGNATION:NEXT`, `CLOSE`.

Ikkala bot **bir xil javob**, bir xil callback'lar, hatto bir xil imlo xatosi
(`PAGNATION`) — bitta kod bazasi, ikki brend.

## 4. `file_id` keshi — empirik tasdiq

Bir xil Instagram reel'ini uch botga yubordim. Telegram fayl
metama'lumotlaridagi `date` maydoni faylning **Telegram'ga birinchi yuklangan
vaqtini** ko'rsatadi:

| Bot | `file_unique_id` | Hajm | Fayl sanasi | Xulosa |
|---|---|---:|---|---|
| `@MixSaverBot` | `AgAD2gsAAmf2xFA` | 1 462 369 | 2026-09-02 18:18:23 | kesh |
| `@TopSaverBot` | `AgAD2gsAAmf2xFA` | 1 462 369 | 2026-09-02 18:18:23 | **aynan shu fayl** |
| `@Saqlabot` | `AgADaAwAApvkxVA` | 1 462 369 | 2026-09-02 18:18:05 | boshqa kesh, bir manba |
| `@tiktockbot` | `AgADPKsAAhta0Ug` | 2 580 205 | **2026-09-04 14:37:51** | **jonli yuklash** |

`file_unique_id` Telegram'da global. `@MixSaverBot` va `@TopSaverBot` da u
**bir xil** — ya'ni bu ikki bot **bitta faylni** ulashadi: umumiy backend yoki
umumiy kesh omborxonasi. So'rov ~1 soniyada bajarildi, yt-dlp umuman
ishlamadi.

`@Saqlabot` fayl nomi `SaveVid_Net_...` bilan boshlanadi — u **savevid.net**
tashqi xizmatini ishlatadi, o'z ekstraktori yo'q.

## 5. Majburiy obuna — hukmron monetizatsiya

17 ta sinalgan botdan **6 tasi** kanal obunasini talab qildi.

Ikki xil sifat darajasi aniqlandi:

```
@tisavebot / @Tele_Save_Bot / @YTfinderbot:
    callback_data = "VERIFY:instagram:DcyToM_IdCv"   ← so'rov saqlanadi
    → obunadan keyin video avtomatik keladi

@YuklaydiBot:
    callback_data = "s_check:ig:NULL"                 ← so'rov YO'QOLADI
    → foydalanuvchi havolani QAYTA yuborishi kerak
```

Bu bizning UX qarorimiz uchun aniq ko'rsatma: gate qo'yilsa ham, kutilayotgan
so'rovni saqlash shart.

`@tisavebot`, `@Tele_Save_Bot`, `@YTfinderbot` — matn, callback formati va
oqim bir xil; uchalasi ham `@TaronaBot` ga yo'naltiradi. Bitta operator.

## 6. Reklama yuki

`@ttsavebot` tarixi (2026-08 → 09): VPN reklamalari (5+), kazino
(`@JetTon`, Stake, 1xBet), "NFT sovg'a" o'yinlari. Kontent bilan aralashib
ketgan.

`@TopSaverBot` videoni yuboradi, **so'ng darhol VPN reklamasi** qo'shadi.

`@download_it_bot` — reklama o'rniga **o'z bot oilasini** targ'ib qiladi
(`@voice_remover_bot` — vokal ajratish, `@AudioNinjaBot` — Shazam,
`@Mad_AI_Bot`, `@ChatzillaBot`, `@AximoBot`). Bu ancha toza model.

## 7. Alohida e'tiborga loyiq xususiyatlar

* **Yosh chegarasi** (`@download_it_bot`) — 18+ tasdiq, `ageOk` callback.
  17 botdan faqat bittasida bor. Huquqiy jihatdan kuchli tomon.
* **Inline rejim** — `@download_it_bot`: `(video|music|all|my) your search query`;
  `@SaveYoutubeBot`: "Поиск на YouTube..."; `@YTfinderbot`, `@Gozilla_bot`,
  `@tiktockbot`, `@vedioyuklarobot` da ham yoqilgan.
* **Telegram Business** — `@Gozilla_bot`, `@tiktockbot`, `@vedioyuklarobot`
  `can_connect_to_business: true`.
* **Guruhda ishlash** — `@Saqlabot` ("Guruhga qo'shish"), `@tiktockbot`
  (`can_join_groups: true`).
* **Yuklashdan keyingi amal** — `@Saqlabot`: video ostida
  "📥 Qo'shiqni yuklab olish" (`SEARCH_MUSIC`) tugmasi.
* **Platforma bo'yicha bo'linish** — `@tele_story_bot` Instagram'ni o'zi
  qilmaydi, `@get_insta_story_bot` ga yo'naltiradi.
* **Brendlash** — deyarli barchasi caption'ga ko'rinmas belgi + manba havolasi
  qo'yadi: `​​📥 Downloaded via @MixSaverBot`, `​​❤️ @TopSaverBot`.
