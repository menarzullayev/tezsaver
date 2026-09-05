# Professional darajaga chiqish — imkoniyatlar ro'yxati

> Tuzildi: 2026-09-05. Manba: Bot API changelog (8.3 → 10.3), `/home/nsn/Telegram`
> dagi qo'shni loyihalar tahlili, TezSaver kodini o'lchash.

## Asosiy topilma

`aiogram==3.31.0` → **`__api_version__ = "10.3"`**, ya'ni Telegram'ning eng
so'nggi Bot API'si allaqachon o'rnatilgan. Lekin `app/` da tekshirildi:

| Imkoniyat                     | Ishlatiladimi   |
| ----------------------------- | --------------- |
| `message_effect_id`           | ❌              |
| `paid_media`                  | ❌              |
| `show_caption_above_media`    | ❌              |
| `link_preview_options`        | ❌              |
| `cover` / `start_timestamp`   | ❌              |
| `checklist`, `suggested_post` | ❌ (kerak emas) |
| `business_connection`         | ❌              |

Hozir `send_video` faqat to'rtta maydon uzatadi
([download.py:559](../../app/handlers/download.py#L559)):
`video`, `caption`, `duration`, `supports_streaming`.

**Ya'ni yangilanish kerak emas — shunchaki foydalanilmagan.**

---

## A. Yuborish sifati — arzon, darhol ko'rinadi

Bu guruh mijoz botni "professional" deb his qilishiga eng ko'p ta'sir qiladi
va kod o'zgarishi eng kichik.

### A1. `width` / `height` uzatilmayapti — xato

`DownloadedFile` da `width` va `height` bor, `duration_s` uzatiladi, lekin
o'lchamlar **uzatilmaydi**. Natijada Telegram video nisbatini o'zi taxmin
qiladi — vertikal (Reels, TikTok, Shorts) videolar noto'g'ri kadrda
ko'rsatilishi mumkin.

_Kuch: bir necha qator. Ta'siri: har bir vertikal videoda._

### A2. `cover` — video muqovasi (Bot API 8.3)

Hozir Telegram videoning tasodifiy kadrini muqova qilib oladi. `cover` bilan
YouTube/Instagram'ning **o'z thumbnail'ini** qo'yish mumkin — bu raqobatchi
botlardan darhol ajratadi.

_Kuch: kichik (thumbnail yt-dlp metadata'sida allaqachon bor)._

### A3. `start_timestamp` — belgilangan soniyadan boshlash (Bot API 8.3)

YouTube havolasidagi `?t=142` hozir e'tiborsiz qoldiriladi. Uni uzatib,
video aynan o'sha joydan ochilishini ta'minlash mumkin.

_Kuch: kichik. `url_parser` da `t` parametrini o'qish kerak._

### A4. `show_caption_above_media`

Sarlavha video **ustida** turadi — uzun nomlar kesilmaydi va brend ko'rinadi.

_Kuch: bitta parametr._

### A5. `link_preview_options`

Bot xabarlarida keraksiz havola ko'rinishlarini o'chirish yoki kichraytirish.
Hozir bu boshqarilmaydi.

_Kuch: bitta parametr._

### A6. `message_effect_id` — yetkazishda effekt

Fayl yuborilganda animatsiya. Kichik narsa, lekin "tirik" his beradi.
Faqat shaxsiy chatlarda ishlaydi — bizning holat aynan shu.

_Kuch: bitta parametr + reyestrga sozlama._

---

## B. Daromad — yuridik shaxssiz ishlaydigan yo'llar

MChJ/YaTT yo'qligi Click/Payme'ni to'sadi, lekin **Stars to'silmaydi**.

### B1. `sendPaidMedia` — bitta yuklashni Stars'ga sotish

Bot API 9.3 dan boshlab chegara **25 000 Stars**. Bu obunadan mustaqil
ikkinchi daromad oqimi: foydalanuvchi PRO sotib olmasdan, aynan shu bitta
4K faylni Stars evaziga oladi.

Homiy modeli bilan yaxshi qo'shiladi: gate — bepul yo'l, paid media — sabri
yo'qlar uchun tezkor yo'l.

_Kuch: o'rta. Yangi handler + narx sozlamasi + `successful_payment` oqimi
(u allaqachon Stars uchun yozilgan va sinalgan)._

### B2. `getMyStarBalance` (Bot API 9.1)

Admin panelda Stars balansi. Hozir balansni bilish uchun Telegram ilovasiga
kirish kerak.

_Kuch: bir necha qator._

### B3. `giftPremiumSubscription` (Bot API 9.0)

PRO'ni sovg'a qilish. Marketing uchun: "do'stingga PRO sovg'a qil" —
o'z-o'zidan tarqalish mexanizmi.

_Kuch: o'rta._

---

## C. Gate'ni kuchaytirish — daromadning o'zagi

Homiy modeli butun loyihaning asosi, shuning uchun bu guruh eng qimmatli.

### C1. Join-request gate (Bot API 10.1)

`sendChatJoinRequestWebApp` + `answerChatJoinRequestQuery`.

Hozirgi gate zaifligi: foydalanuvchi kanalga qo'shiladi, faylni oladi,
darhol chiqib ketadi. Homiy pul to'laydi, lekin obunachi qolmaydi.

Join-request modelida foydalanuvchi **kirish so'rovi** yuboradi, bot uni
tekshiradi va tasdiqlaydi — chiqib ketish ancha qiyinlashadi va homiy
haqiqiy o'sish oladi.

**Bu bizda allaqachon isbotlangan:** `vectorguard` aynan shu ikki metodni
ishlatadi (`src/vectorguard/services/verification.py:70`). Kod naqshini
ko'chirish mumkin.

_Kuch: o'rta-katta. Lekin homiyga sotiladigan qiymatni sezilarli oshiradi._

### C2. Ephemeral messages — RAD ETILDI (2026-09-06)

Yuklovchi botning butun ma'nosi — faylni **olib qolish**. Uni o'chirib
yuborish mahsulotning asosiy va'dasiga qarshi ishlaydi. `docs/research/` dagi
17 ta raqobatchidan **bittasi ham** buni qilmaydi — bu tasodif emas.

Bepul foydalanuvchida o'chirib PRO'da qoldirish varianti ham rad etildi:
botni almashtirish narxi nolga teng, o'nlab bir xil bot bor, va bunday cheklov
jazo bo'lib qabul qilinadi. Gate ko'rishlarini oshirish uchun C1
(join-request) ishlatiladi — u foydalanuvchidan hech narsa tortib olmaydi.

Taklifning asli: fayl N daqiqadan keyin o'chsa (1) mualliflik huquqi ta'siri
kamayadi, (2) qayta yuklashda gate qayta ko'rinadi. Ikkala foyda ham haqiqiy,
lekin ikkalasi ham foydalanuvchi hisobidan.

### Ikki raqam bir-biriga mos kelmasligi — ATAYLAB (2026-09-06)

Botni bloklagan foydalanuvchi admin panelidagi hisobdan chiqadi, lekin homiy
hisobotida obunachi bo'lib qolaveradi. Bu xato emas.

Homiy **kanal obunachisini** sotib oladi, bot foydalanuvchisini emas. Odam
kanalda qolgan va postlarni ko'raveradi — ya'ni homiy to'lagan narsani olgan.
Uni obunachidan chiqarish homiyga haqiqatdan kam ko'rsatish bo'lardi.

Teskarisi ham to'g'ri ishlaydi: kanaldan chiqib, botni ishlatishda davom
etgan odam bot foydalanuvchisi bo'lib qoladi, obunachi esa emas.

### C3. Rich Messages (Bot API 10.1–10.3)

Tuzilgan matn bloklari, yig'iladigan sitatalar. Gate va PRO ekranlarini
ancha chiroyli qiladi.

_Kuch: o'rta. Estetik, shoshilinch emas._

---

## D. Qo'shni loyihalardan olinadigan narsalar

### D1. `TelePlay` — ko'p-bot parallel yuklash

TelePlay Telegram'ni cheksiz xotira sifatida ishlatadi va faylni **to'liq
yuklab olmasdan** oqim qiladi; tezlik uchun bir nechta bot tokenini parallel
ishlatadi (`TELEGRAM_HELPER_BOT_TOKENS`).

TezSaver uchun: katta fayllarni yuborishni tezlashtirish yo'li — lokal Bot
API serveridan keyingi keyingi qadam.

### D2. `vectorguard` — ko'p-bot arxitektura

Bitta backend bir nechta bot tokenini boshqaradi. TezSaver kelajakda oq-yorliq
(white-label) sifatida sotilsa — tayyor naqsh.

### D3. `tgplatform` — Mini App + analitika + ko'p-ijarachilik

Homiylar uchun **self-service kabinet** (v2 rejasida turgan band) aynan shu
loyihadagi Mini App naqshi bilan qurilishi mumkin: homiy o'z slotini,
obunachilar sonini va muddatini o'zi ko'radi — bizga `/slot_hisobot` yozish
kerak bo'lmaydi.

### D4. `tezkinobot` — `core/` ajratish

Biznes mantiq aiogram va FastAPI'dan mustaqil qatlamda. TezSaver hozir
handler'larga bog'liqroq; Mini App qo'shilganda bu ajratish kerak bo'ladi.

### D5. `StoryFetchBot` — bevosita qarindosh

Story yuklovchi bot, 295 Python fayli, `docs/` da to'liq PRD va ROADMAP.
Ikkalasi ham yuklovchi — funksiya va kod takrorlanishi ehtimoli yuqori.
**Birlashtirish yoki modul almashish imkoniyatini alohida ko'rib chiqish
kerak.**

---

## E. Qilinmasligi kerak

| Nima                                     | Nega                                      |
| ---------------------------------------- | ----------------------------------------- |
| Checklists, Suggested Posts, Communities | Yuklovchi botga aloqasi yo'q              |
| Stories API                              | Bizda kanal kontenti yo'q                 |
| Business connection                      | Foydalanuvchi bazasi 3 kishi — erta       |
| TikTok proxy                             | Qaror qabul qilingan: hozircha tegilmaydi |

---

## Tavsiya etilgan tartib

Har bir bosqich mustaqil qiymat beradi, oldingisini kutmaydi.

1. **A guruhi to'liq** — bir kunlik ish, botning ko'rinishi darhol o'zgaradi.
2. **B1 (`sendPaidMedia`)** — yagona daromad oqimini ikkiga chiqaradi,
   yuridik shaxs kerak emas.
3. **C1 (join-request gate)** — homiyga sotiladigan qiymatni oshiradi;
   `vectorguard` da naqsh tayyor.
4. **C2 (ephemeral)** — gate ko'rishlarini takrorlaydi.
5. **D3 (homiy kabineti)** — faqat homiylar soni 3–5 taga yetgach.

Foydalanuvchi va homiy soni nol bo'lganida **A dan boshqasi shoshilinch
emas** — [tezsaver-project] xotirasidagi qayd: bo'g'iz kodda emas, sotuvda.
