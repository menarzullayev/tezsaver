# Serverga ko'chish rejasi

> Tuzildi 2026-09-07. Bajarish: **~2026-10-07** (bir oydan keyin).
> Hozirgi holat o'lchandi, taxmin qilinmadi.

## Eng muhim topilma: ko'chiriladigan ma'lumot deyarli yo'q

| Nima | Hajm |
| --- | --- |
| MySQL bazasi | **0.5 MB** |
| `users` / `downloads` / `media_cache` | 3 / 18 / 11 qator |
| `payments` / `sponsors` | 3 / 0 |
| O'zgartirilgan sozlamalar | 3 ta (qolgan 39 tasi standart) |
| Redis kalitlari | 7 ta |
| Bot API server volumi | **88 KB** |

Ya'ni bu **ma'lumot ko'chirish loyihasi emas** — toza o'rnatish va kichik
nusxa. Rejaning qiymati ma'lumotda emas, **almashtirish tartibida**: ikkita
tuzoq bor va ikkalasi ham botni o'ldiradi.

---

## Ikki tuzoq

### 1. `logOut` — lokal Bot API serveri bilan token bog'lanadi

Bot hozir **lokal Bot API serveridan** foydalanadi (`tezsaver-botapi`,
127.0.0.1:8082). Token bir server nusxasiga bog'lanadi. Yangi mashinada
lokal server ishga tushirilishidan **oldin** eskisidan chiqish shart:

```
POST http://127.0.0.1:8082/bot<TOKEN>/logOut
```

Undan keyin **10 daqiqa** kutiladi — Telegram shu muddat ichida tokenni
qabul qilmaydi. Bu rejalashtirilgan uzilish, kutilmagan emas.

### 2. `409 Conflict` — ikkita polling bir vaqtda ishlay olmaydi

Eski bot to'xtatilmasdan yangisi ishga tushirilsa, ikkalasi ham
`getUpdates` ga uriladi va Telegram ikkalasini ham rad etadi. Tartib qat'iy:
**avval eskisini to'xtatish, keyin yangisini ko'tarish.**

---

## Bajarish tartibi

1. **Server tayyorlash** (ko'chishdan oldin, botga tegmasdan)
   - Docker, Python 3.12, ffmpeg
   - MySQL va Redis konteynerlari
   - `telegram-bot-api` konteyneri (lokal server, 2 GB yuklash uchun)
   - `.env` **qo'lda** to'ldiriladi — eski fayl ko'chirilmaydi
   - `alembic upgrade head` → `f7d2a4c86b19`

2. **Quruq sinov** — bot **ishga tushirilmasdan**: baza ulanishi, Redis,
   ffmpeg, yt-dlp tekshiriladi. Shu bosqichda token umuman ishlatilmaydi.

3. **Ma'lumot nusxasi** (0.5 MB — soniyalar)
   - `mysqldump` → yangi bazaga
   - Redis **ko'chirilmaydi**: 7 ta kalit, hammasi kesh va FSM

4. **Almashtirish** (uzilish oynasi ~15 daqiqa)
   - `systemctl stop tezsaver` (eski)
   - Eski lokal serverda `logOut`
   - **10 daqiqa kutish**
   - Yangi serverda bot ishga tushiriladi

5. **Tekshiruv** — jonli: `/start`, bitta havola yuklash, `/tarix`,
   `/admin`. Loglar toza bo'lishi kerak.

---

## Keyingi qadam: webhook

Ko'chish tugagach polling o'rniga webhook. Buni **ko'chish bilan birga
qilmaslik kerak** — ikkita o'zgarish bir vaqtda yiqilsa, qaysi biri
sababchi ekani bilinmaydi.

Webhook HTTPS talab qiladi, ya'ni domen va sertifikat. O'sha
infratuzilma **Mini App uchun ham kerak** — shuning uchun ikkalasi
ko'chishdan keyin ketma-ket keladi, oldin emas.

---

## Nima hal bo'lmaydi

**TikTok baribir ishlamaydi.** U O'zbekistonda tarmoq darajasida
bloklangan va `hsm.sammu.uz` ham O'zbekistonda (o'lchandi: 15 ms ping).
Serverga ko'chish buni hal qilmaydi — hal qilish uchun mamlakatdan
tashqaridagi proxy kerak, bu alohida qaror.

**`file_id` keshi — tekshirilishi kerak.** Lokal Bot API serveri bergan
`file_id` yangi server nusxasida ishlashi kafolatlanmagan. Almashtirishdan
keyin birinchi ish: keshdagi bitta faylni qayta yuborib ko'rish. Ishlamasa
`media_cache` tozalanadi — **11 qator, yo'qotish nolga teng**.

---

## Alohida band: hozirgi disk

Ko'chish bilan bog'liq emas, lekin o'lchov paytida chiqdi:

```
/dev/nvme0n1p6  366G  334G   14G  97%  /
```

Root disk **97%** to'lgan. Bot hozir kam joy egallaydi (Bot API volumi
88 KB), lekin 2 GB lik fayl yuklansa bo'sh joy yetmay qolishi mumkin.
Bu bir oy kutmaydi — ko'chishdan **oldin** hal qilinsin.
