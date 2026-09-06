# Shazam uslubida audio aniqlash — tadqiqot

> Tuzildi: 2026-09-06  
> Maqsad: videodagi / ovozli xabardagi musiqani qo'shiq nomi va artist bilan
> aniqlash imkoniyatini TezSaver ga qo'shish mumkinligini baholash.  
> Manbalar: raqobatchi sinovlari (`bot-testlari.md`, `botlar-inventarizatsiya.md`),
> TezSaver kodi, Bot API / recognition API hujjatlari.

---

## Qisqa xulosa

| Savol                     | Javob                                                                   |
| ------------------------- | ----------------------------------------------------------------------- |
| Texnik jihatdan mumkinmi? | **Ha** — ffmpeg + recognition API yetarli                               |
| Shazam kabi ishlaydimi?   | **Ha**, agar audio fingerprint xizmati ulansa                           |
| TezSaver yadrosiga mosmi? | **O'rta** — ffmpeg bor; voice/video handler va servis qo'shiladi        |
| Hozir qo'shish kerakmi?   | **Yo'q** — birinchi homiy/gate dan keyin; alohida bosqich               |
| Eng tez sinov yo'li       | [ShazamIO](https://github.com/shazamio/ShazamIO) + ovozli xabar handler |
| Production tavsiyasi      | [AudD](https://audd.io/) — rasmiy API, aniq billing                     |

---

## 1. Nima qilmoqchimiz

Foydalanuvchi quyidagilardan birini yuboradi:

1. **Ovozli xabar** (voice) — telefon yonida ijro etilgan qo'shiq
2. **Video / video note** — fonda musiqa bor
3. **Yuklangan reel** — havola orqali yuklab olingan videodan keyin **«Qo'shiqni top»** tugmasi

Bot javob beradi:

- qo'shiq nomi, artist
- ixtiyoriy: Spotify / Apple Music / YouTube qidiruv havolalari
- ixtiyoriy: **MP3 yuklab olish** (yt-dlp orqali, mavjud yadro)

Bu **matn bo'yicha qidiruv emas** — audio **barmoq izi** (fingerprint) orqali
aniqlash.

---

## 2. «Shazam» deb ataladigan ikki xil mahsulot

Bozorda ko'p bot nomida «Shazam» bor, lekin oqimlar farq qiladi.

| Turi                        | Mexanizm                                     | Raqobatchi                        | TezSaver uchun                              |
| --------------------------- | -------------------------------------------- | --------------------------------- | ------------------------------------------- |
| **Haqiqiy audio ID**        | 5–15 s namuna → fingerprint → bazadan moslik | `@AudioNinjaBot`, `@Flow_Songbot` | **Maqsadimiz shu**                          |
| **Matn qidiruv**            | Foydalanuvchi yozadi → YouTube/VK ro'yxat    | `@utezbot`, `@eshitbot` (219k+)   | Alohida modul (P2)                          |
| **Yuklagandan keyin tugma** | Video ostida «musiqa qidir»                  | `@Saqlabot` (`SEARCH_MUSIC`)      | Sinergiya nuqtasi — biz ham shunday qilamiz |

`@utezbot` sinovida: matn → top-10, `callback_data: TRACK:<youtube_id>`,
`PAGNATION:NEXT`. Bu **Shazam emas**, YouTube qidiruv `[o'lchandi]`.

---

## 3. Raqobatchilar (O'zbek Telegram bozori)

Manba: `botlar-inventarizatsiya.md` (2026-09-04, 29 ta bot).

### Yuklovchi + «Shazam» nomi

| Bot                | E'lon                       |
| ------------------ | --------------------------- |
| `@Tele_Save_Bot`   | Shazam · Instagram · Tiktok |
| `@vedioyuklarobot` | TARONA · SHAZAM · YUKLOVCHI |
| `@Saqlabot`        | … Music (tugma bilan)       |

### Asosan musiqa / Shazam botlari

`@utezbot`, `@eshitbot`, `@MuzikalarBot`, `@TinglaBot`, `@kuynavobot`,
`@Mixvk_bot`, `@Vkmbot_musikbot` — alohida kategoriya, ko'pincha matn qidiruv
yoki VK musiqa.

### Bot oilasi

`@download_it_bot` o'z ekotizimida `@AudioNinjaBot` (Shazam) va
`@voice_remover_bot` (vokal ajratish) ni alohida bot sifatida targ'ib qiladi
`[o'lchandi]`.

**Xulosa:** talab bor; differensiator — **yuklovchi + reel dan keyin bir
tugmada aniqlash**, alohida bot ochmasdan.

`tezsaver-features.md` da band 20 (Shazam) **P1** da, ochiq savol 5:
_«Musiqa/Shazam MVP ichidami yoki keyingi bosqichda?»_ — hozircha keyingi
bosqich.

---

## 4. Texnik oqim

```
┌─────────────────────────────────────────────────────────────┐
│ Kirish                                                      │
│  • message.voice                                            │
│  • message.video / video_note                               │
│  • callback: identify:<download_id>  (yuklangan videodan)   │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ Telegram → disk                                             │
│  Bot API download (voice OGG/OPUS, video MP4)               │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ ffmpeg                                                      │
│  • audioga ajratish (-vn)                                   │
│  • 8–15 soniya namuna (o'rtadan yoki eng baland qism)       │
│  • mono, 44100 Hz, kichik WAV/MP3 (~500 KB)                │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ Recognition API                                             │
│  ShazamIO (sinov) yoki AudD (prod)                          │
└──────────────────────────┬──────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│ Javob                                                       │
│  nom · artist · albom · havolalar                           │
│  ixtiyoriy: yt-dlp bilan MP3 yuklab berish                  │
└─────────────────────────────────────────────────────────────┘
```

### Namuna kesish strategiyasi

| Strategiya                          | Qachon                                |
| ----------------------------------- | ------------------------------------- |
| O'rtadan 12 s                       | Standart (Shazam ham ~10 s ishlatadi) |
| Bir nechta oyna (0–12, o'rta, oxir) | Birinchi oyna topilmasa               |
| Foydalanuvchi `?t=` vaqti           | Reel kesilgan bo'lsa, shu nuqtadan    |

---

## 5. TezSaver dagi hozirgi holat

### Bor

| Komponent          | Fayl / izoh                                                 |
| ------------------ | ----------------------------------------------------------- |
| ffmpeg / ffprobe   | `app/services/media_tools.py` — `probe_duration`, `trim`    |
| yt-dlp yuklash     | `app/services/extractor.py` — topilgan trekni yuklash uchun |
| arq worker         | `app/worker.py` — uzoq operatsiya botni bloklamasligi uchun |
| Limit / PRO tizimi | `app/config/registry.py`, `limits.*`, `pro.*`               |
| Tarix              | `Download` modeli — natijani saqlash mumkin                 |

### Yo'q

| Komponent                                        | Kerak                                            |
| ------------------------------------------------ | ------------------------------------------------ |
| `message.voice` / `video` / `video_note` handler | Yangi router                                     |
| Audioga ajratish (`extract_audio_sample`)        | `media_tools.py` kengaytma                       |
| Recognition servisi                              | `app/services/music_id_service.py` (nom taklifi) |
| Kunlik «identify» limiti                         | `limits.daily_identify` yoki `music.*` registry  |
| i18n matnlar                                     | `app/i18n/catalog.py`                            |
| Testlar                                          | unit (ffmpeg mock) + integration (ShazamIO stub) |

Hozirgi handlerlar faqat **matn/caption dagi havola** va P2P chek rasmini
qabul qiladi — ovoz/video yo'q.

---

## 6. Recognition API taqqoslash

| Variant                                              | Narx                               | Bazа                   | SDK              | Xavf                            |
| ---------------------------------------------------- | ---------------------------------- | ---------------------- | ---------------- | ------------------------------- |
| **[ShazamIO](https://github.com/shazamio/ShazamIO)** | Bepul                              | Shazam (reverse)       | Python async     | API o'zgarsa sindi; rasmiy emas |
| **[AudD](https://audd.io/)**                         | ~$5 / 1000 so'rov; 300 bepul trial | 160M+ trek             | REST, Python SDK | Pullik; barqaror                |
| **[ACRCloud](https://www.acrcloud.com/)**            | Enterprise, custom                 | 150M+                  | Murakkab         | Overkill (broadcast monitoring) |
| **Apple ShazamKit**                                  | Bepul (Apple)                      | Shazam                 | iOS/macOS only   | Telegram bot uchun **mos emas** |
| **[Dejavu](https://github.com/worldveil/dejavu)**    | Bepul (self-host)                  | **Faqat o'z bazangiz** | Python           | Shazam o'rniga emas             |

### AudD endpointlari (qisqa)

| Endpoint                      | Maqsad                           | Fayl hajmi            |
| ----------------------------- | -------------------------------- | --------------------- |
| `https://api.audd.io/`        | Bitta qo'shiq, tez (~0.1–1.5 s)  | ≤ ~10 MB, ~12 s audio |
| `https://enterprise.audd.io/` | Uzun fayl, ko'p trek + timestamp | Cheksiz (chunk)       |

Manba: [AudD docs](https://docs.audd.io/).

### Tavsiya

1. **Sinov / MVP:** ShazamIO — tez integratsiya, xarajat nol
2. **Production:** AudD — billing aniq, rasmiy shartnoma yo'li bor
3. **Fallback:** birinchi ShazamIO, xato bo'lsa AudD (ixtiyoriy)

---

## 7. Cheklovlar va foydalanuvchi kutishlari

Bot **«topildi» / «topilmadi»** deb aniq javob berishi kerak — 100% emas.

| Holat                              | Kutilgan natija      |
| ---------------------------------- | -------------------- |
| Reel fon musiqasi (trend trek)     | Ko'pincha ✅         |
| Vlog — gap + fon musiqasi          | Ko'pincha ❌         |
| Remix, live, DJ set                | ⚠️ qisman            |
| O'zbek / mahalliy treklar          | ⚠️ bazada kamroq     |
| Original soundtrack (film)         | Ba'zan ✅, ba'zan ❌ |
| Juda qisqa (< 3 s) yoki past sifat | ❌                   |
| Faqat shovqin / olomon             | ❌                   |

Foydalanuvchiga `/help` da qisqa tushuntirish: _«Fon musiqasi aniq bo'lishi
kerak; gapiruvchi ovoz bo'lsa topilmasligi mumkin»_.

---

## 8. Xarajat va monetizatsiya

AudD (2026, taxminiy):

| Hajm          | Narx             |
| ------------- | ---------------- |
| Trial         | 300 so'rov bepul |
| Pay-as-you-go | ~$5 / 1000       |
| 100k/oy       | ~$450/oy         |

Misol: 100 FA × 2 aniqlash/kun = 200/kun ≈ 6000/oy ≈ **~$30/oy** (AudD).

**Model takliflari:**

| Tier  | Limit                         | To'lov                  |
| ----- | ----------------------------- | ----------------------- |
| Bepul | 1–3 aniqlash / kun            | —                       |
| PRO   | 20 / kun                      | mavjud PRO obuna        |
| Stars | 5–10 ⭐ / qo'shimcha aniqlash | AudD xarajatini qoplash |

ShazamIO bilan boshlashda xarajat nol — limit baribir kerak (API abuse va
server yuki).

---

## 9. Huquqiy va siyosiy eslatmalar

- **ShazamIO** — reverse-engineered; kichik loyiha uchun keng tarqalgan,
  uzoq muddatda Shazam o'z API sini o'zgartirishi mumkin.
- **AudD / ACRCloud** — litsenziyali recognition; enterprise uchun xavfsizroq.
- **Topilgan trekni yuklab berish** — mavjud yt-dlp oqimi bilan bir xil
  copyright masalasi; faqat **aniqlash** (metadata) kamroq muammo.
- Telegram **raqamli xizmat** uchun Stars siyosati — aniqlashni Stars bilan
  sotish mumkin; tashqi Click/Payme bot ichida emas `[tadqiqot]`.

---

## 10. Arxitektura taklifi (implementatsiya rejası)

### Yangi modullar

```
app/
  handlers/
    music_id.py          # voice, video, callback identify:*
  services/
    music_id_service.py  # recognize(path) → TrackMatch | None
  services/
    media_tools.py       # + extract_audio_sample(...)
  config/
    registry.py          # music.enabled, music.daily_limit, music.provider
```

### `TrackMatch` (dataclass)

```python
@dataclass(frozen=True)
class TrackMatch:
    title: str
    artist: str
    album: str | None
    release_date: str | None
    spotify_url: str | None
    apple_music_url: str | None
    youtube_search_query: str  # yt-dlp qidiruv uchun
    provider: str              # "shazamio" | "audd"
    confidence: float | None
```

### Registry kalitlari (taklif)

| Kalit                          | Default    | Izoh                       |
| ------------------------------ | ---------- | -------------------------- |
| `music.enabled`                | `false`    | Feature flag               |
| `music.provider`               | `shazamio` | `shazamio` \| `audd`       |
| `music.daily_limit_free`       | `3`        | Bepul foydalanuvchi        |
| `music.daily_limit_pro`        | `20`       | PRO                        |
| `music.sample_seconds`         | `12`       | ffmpeg namuna uzunligi     |
| `music.offered_after_download` | `true`     | Video ostida tugma         |
| `audd.api_token`               | —          | `.env` (commit qilinmasin) |

### Worker

Recognition 2–10 s davom etishi mumkin — **in-process** yoki **arq** orqali;
`service.use_worker=true` bo'lsa workerda bajarish mantiqiy.

### Integratsiya nuqtalari

1. **Mustaqil:** ovozli xabar yuborish → javob
2. **Sinergiya:** `download.py` — muvaffaqiyatli video yuborilgach inline tugma
   `🎵 Qo'shiqni top` → `identify:<job_id>` (diskdagi fayl yo'li saqlangan
   bo'lishi kerak yoki qisqa vaqt kesh)
3. **Buyruq:** `/musiqa` — qisqa yo'riqnoma

---

## 11. Bosqichlar

### Bosqich A — MVP (1–2 kun)

- [ ] `music.enabled` flag
- [ ] `extract_audio_sample()` — ffmpeg
- [ ] ShazamIO integratsiya
- [ ] `message.voice` handler
- [ ] Kunlik limit
- [ ] i18n: topildi / topilmadi / limit
- [ ] Unit test (ffmpeg mock, servis stub)

### Bosqich B — TezSaver sinergiyasi (1 kun)

- [ ] Yuklangan videoda «Qo'shiqni top» tugmasi
- [ ] Topilsa: YouTube qidiruv havolasi yoki MP3 yuklash
- [ ] Tarixga `platform=music_id` yozuv

### Bosqich C — Production (keyinroq)

- [ ] AudD provider + `.env` token
- [ ] Stars: qo'shimcha aniqlash
- [ ] Admin: aniqlash statistikasi (hit rate, provider xatolar)
- [ ] Ko'p oyna fallback (3 ta 12 s sample)

### Bosqich D — ixtiyoriy (P2)

- [ ] Matn bo'yicha qidiruv (`@utezbot` naqshi) — **Shazam emas**
- [ ] Inline: `@bot qo'shiq nomi`
- [ ] Enterprise AudD — uzun DJ set / podcast

---

## 12. Qabul qilinadigan qarorlar (draft)

| #   | Qaror                             | Taklif                                 |
| --- | --------------------------------- | -------------------------------------- |
| Q1  | Alohida bot yoki TezSaver ichida? | **TezSaver ichida** — reel sinergiyasi |
| Q2  | Birinchi provider?                | **ShazamIO** (sinov), keyin AudD       |
| Q3  | Qachon ship?                      | Homiy/gate ishga tushgach              |
| Q4  | Bepul limit?                      | 3/kun; PRO 20/kun                      |
| Q5  | Matn qidiruv ham kerakmi?         | Keyingi bosqich (alohida modul)        |

---

## 13. Ochiq savollar

1. Yuklangan videodan aniqlashda fayl diskda qancha turadi? (hozir yuborilgach
   o'chiriladimi?)
2. PRO foydalanuvchiga aniqlash bepulmi yoki alohida Stars?
3. Topilgan trekni to'g'ridan-to'g'ri MP3 yuborishmi yoki faqat havola?
4. `@menarzullayev` AudD trial ochib sinov qilamizmi?

---

## 14. Bog'liq hujjatlar

- `docs/research/tezsaver-features.md` — P1 band 19–20 (musiqa qidiruv, Shazam)
- `docs/research/bot-testlari.md` — `@utezbot`, `@Saqlabot`, `@AudioNinjaBot`
- `docs/09-development-plan/professional-features.md` — asosiy sprint yakunlangan
- `app/services/media_tools.py` — ffmpeg mavjudligi
- [ShazamIO](https://github.com/shazamio/ShazamIO) · [AudD docs](https://docs.audd.io/)

---

## 15. Yakun

**Videodagi audiodan qo'shiq topish** TezSaver texnik stackiga mos keladi.
Asosiy ish — yangi handler, `extract_audio_sample`, recognition servisi va
limitlar. Raqobatda ko'p «Shazam» nomi bor, lekin **reel yuklagandan keyin
bir tugmada aniqlash** hali kam uchraydi — bu TezSaver uchun aniq differensiator.

Keyingi qadam: Bosqich A MVP yoki AudD trial bilan jonli sinov (3–5 ta reel +
ovozli xabar).
