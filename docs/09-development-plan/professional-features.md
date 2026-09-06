# Professional darajaga chiqish — holat

> Tuzildi 2026-09-05, bajarildi 2026-09-06 (56 commit, 1099 test).
> Manba: Bot API changelog (8.3 → 10.3), `/home/nsn/Telegram` dagi qo'shni
> loyihalar tahlili, TezSaver kodini o'lchash.

## Asosiy topilma

`aiogram==3.31.0` → **`__api_version__ = "10.3"`**, ya'ni Telegram'ning eng
so'nggi Bot API'si allaqachon o'rnatilgan edi va **bittasi ham
ishlatilmagan**. Yangilanish kerak emasdi — shunchaki foydalanilmagan.

---

## Bajarilgan

### A. Yuborish sifati — to'liq

| Band | Nima qilindi | Commit |
| --- | --- | --- |
| A1 | `width`/`height` uzatilmasdi. Muammo chuqurroq edi: `DownloadResult` da bunday maydonlar **umuman yo'q** edi — extractor o'qirdi, servis qatlami tashlab yuborardi. Metadata bo'sh kelganda (Facebook'da kuzatilgan) `ffprobe` bilan to'ldiriladi. | `94b6809` |
| A2 | Muqova manba thumbnail'idan. Uni **yt-dlp yuklaydi**: Telegram'ga URL bersak, Instagram va Facebook CDN'lari uning so'rovini jimgina rad etardi. | `5ebfb04` |
| A3 | `?t=142`, `2m22s`, `1h2m3s`, `#t=` — hammasi `start_timestamp` bo'lib uzatiladi. Fayl **kesilmaydi**: YouTube "ulashish" tugmasi vaqtni o'zi qo'shadi, ya'ni foydalanuvchi uni tanlamagan bo'lishi mumkin. | `97b0b3c` |
| A4 | Sarlavha caption boshiga qo'shildi va media ustiga chiqdi. Ilgari caption **faqat** brend qatoridan iborat edi. | `02e0e1c` |
| A6 | Yetkazish effekti. Telegram rad etsa — bir marta effektsiz qayta yuboriladi: bu xato fayl yuklab bo'lingandan **keyin** chiqadi. | `34fd74e` |

A5 (`link_preview_options`) A4 bilan birga hal bo'ldi.

### B. Daromad

| Band | Nima qilindi | Commit |
| --- | --- | --- |
| B1 | `sendPaidMedia` — **uch kirish nuqtasi**: gate'ni chetlab o'tish, bepul sifat shiftidan yuqorisi, kunlik limit tugagani. `payments.paid_media_stars = 0` hammasini o'chiradi. | `fffa33e` |
| B1+ | Sotilgan nusxa **alohida keshda** (`media_cache.is_paid`). Umumiy keshda bo'lsa birinchi xaridordan keyin fayl bepul tarqalardi; keshsiz esa har sotuvda qayta yuklanardi. | `6ab05ee` |
| B2 | Admin statistika ekrani **biznes paneliga** aylandi: foydalanuvchi, yuklash, uch xil daromad, Stars balansi. Ilgari faqat kesh raqamlari bor edi. | `d4b8ee3` |
| — | Sotuv raqamlari: platforma va til ulushi, faol soatlar, gate konversiyasi. | `eab950a` |

B3 (`giftPremiumSubscription`) qilinmadi — **tavsifi noto'g'ri edi**,
pastga qarang.

### C. Gate

| Band | Nima qilindi | Commit |
| --- | --- | --- |
| C1 | Kirish so'rovlarini bot tasdiqlaydi — **kanal bo'yicha ixtiyoriy**. Bu yaxshilanish emas, yo'qolgan qo'llab-quvvatlash edi: join-request rejimidagi kanalda gate **hech qachon** o'tmasdi. | `a3ef9a6` |
| C2 | **Rad etildi** — pastga qarang. | `ae4b304` |
| — | Chiqib ketish `chat_member` orqali yoziladi. Hisobot endi uchta raqam beradi: hozir obuna, jami bo'lgan, chiqib ketgan. | `ff09dc7` |
| — | Bot kanaldan chiqarilsa kanal gate'dan olib tashlanadi va adminga xabar boradi. | `d81eaed` |
| — | Kanal qo'shishdan **oldin** tekshiriladi (`getChat` + `getChatMember`). | `ee7c752` |
| — | Slot muddati tugaganda adminga uzaytirish taklifi. Rejalashtiruvchisiz: tekshiruv yuklash oqimiga ilingan, Redis kaliti bilan soatiga bir marta. | `e41a32a` |
| — | Bloklash va qayta ochish yoziladi. `is_blocked` ustuni loyiha boshidan bor edi va hech qachon yozilmagan. | `2f716e2` |
| — | A'zolik yangilanishlari Redis orqali filtrlanadi — begona chat bazaga yetmaydi. | `e76e9c5` |

### D. UI/UX va Telegram imkoniyatlari

Foydalanuvchi ko'radigan har bir ekran qayta ko'rildi. Ro'yxatning yarmi
**yo'qolgan qo'llab-quvvatlash** edi, yaxshilanish emas.

| Nima qilindi | Commit |
| --- | --- |
| Havola xabarning **istalgan joyidan** va caption'dan topiladi. `F.text.regexp()` `re.match` ishlatadi, ya'ni "Mana: https://…" jimgina e'tiborsiz qolardi. | `cffd613` |
| Havola oxiridagi tinish belgilari kesiladi. `(https://youtu.be/x)` → `media_id` `x)` bo'lib rad etilardi; qavslar balansi saqlanadi. | `9e32391` |
| Buyruq menyusi (`setMyCommands`) — til bo'yicha, adminlarga alohida ro'yxat. | `6448b2d` |
| Bot profili: tavsif, qisqa tavsif — Start bosilmasdan oldin ko'rinadigan ekran. | `807127d` |
| TikTok uchun alohida xabar: "bloklangan" deyish, "xato" deyishdan foydaliroq. | `e62f5fd` |
| Standart til — o'zbek. Platforma nomlari to'g'ri yozildi (`Tiktok` → `TikTok`). | `ea86a8b` |
| Yuklash davomida progress ko'rsatkichi va `chat_action`. | `79ea72f` |
| `/start` va `/help` haqiqiy mazmun oldi; `/help` dagi nosozlik bo'limi **yig'iladigan sitatada**. | `b78c2c7` |
| Inline rejim — ilgari `answerInlineQuery` chaqirilmasdi, so'rov osilib qolardi. | `1bcd44a` |
| Homiy kanalda **hech qanday admin huquqi so'ralmaydi** — gate faqat `getChatMember` ga muhtoj. Kanal va guruh scope'lari **alohida**: birinchi urinishda faqat guruh tozalangan edi. | `d9c1dc7` |
| Xato sababi aytiladi (geo-blok, avtorizatsiya, platforma limiti) va "qayta urinish" **faqat qayta urinsa bo'ladigan** xatoda chiqadi. | `fcadbce` |
| Tarix birinchi sahifadan nariga o'tadi: `hist:{page}`, sana, umumiy son. | `e42ccc1` |
| PRO ekrani sozlamalardan **haqiqiy raqamlarni** oladi; limit 0 bo'lsa "cheksiz" deyiladi. | `21e3a10` |
| Sifat tanlovini **bekor qilish** mumkin — ilgari bir marta tanlagan odam har safar so'ralishiga qaytolmasdi. | `59356ad` |
| Taklif tizimi: `?start=ref_<id>`, `/taklif`, bonus kunlik limitga qo'shiladi (2 ta, shifti 20 ta). | `0cf8fff` |


### E. Takrorlanuvchi daromad (2026-09-06, kechqurun)

PRO har oy foydalanuvchining **faol harakati** bilan yangilanardi, ya'ni
churn standart natija edi. Obuna buni teskarisiga o'giradi: ketish endi
harakat talab qiladi.

| Nima qilindi | Commit |
| --- | --- |
| `telegram_payment_charge_id` saqlanadi. Telegram uni **faqat bir marta** — to'lov kelganda beradi, `refundStarPayment` esa boshqa hech narsani qabul qilmaydi. Saqlanmagani uchun `PaymentStatus.REFUNDED` hech qachon yetib bo'lmaydigan enum edi va **har bir sotuv abadiy qaytarilmaydigan** bo'lardi. | `172e2ab` |
| `/qaytarish <id>`: avval Telegram, keyin baza — rad javobi foydalanuvchini pulsiz va PRO'siz qoldirmasligi uchun. | `172e2ab` |
| Stars obunasi (`createInvoiceLink` + `subscription_period`). | `3bed311` |
| Takrorlanuvchi to'lov **bosishdan oldin** aytiladi: qaror `PriceQuote.recurring` da, ekran ham, tugma ham, invoice ham shunga qaraydi. | `0056781` |
| Qaytarish obunani ham to'xtatadi (`editUserStarSubscription`). Ilgari pul qaytib, **keyingi oy yana yechilardi**. | `56bebf6` |
| `sponsors.py` qamrovi 70% → 92%: to'rtta handler umuman sinalmagan edi. | `e597d19` |
| Taklif havolasi bir tegishda nusxalanadi (`CopyTextButton`) va ulashiladi. | `6a46d61` |
| `user_settings.py` 72% → 93%: tugma bilan ochiladigan ekranlar sinalmagan edi. | `8fde6e5` |
| `run()` dan `startup()` ajratildi — ishga tushish ketma-ketligi endi haqiqiy komponentlar bilan sinaladi (`main.py` 62% → 84%). | `9fdc73b` |
| `download.py` 75% → 81%: qayta urinish, namuna va pullik tanlov tugmalari **hech qachon bosilmagan** edi. | `36bf738` |

**Ikkita tuzoq** (ikkalasi ham jimgina noto'g'ri ishlagan bo'lardi):

1. **Yangilanishda Telegram birinchi invoice payload'ini qaytaradi.** Oddiy
   yo'lga yuborsak, har oy o'sha yozuvni tasdiqlashga urinib "allaqachon
   to'langan" xatosiga tushardik — **daromad umuman yozilmasdan**. Endi har
   yangilanish o'z yozuvini va o'z `charge_id` sini oladi, ya'ni alohida
   qaytarilishi ham mumkin.

2. **`subscription_period` faqat 30 kunni qabul qiladi.** Admin
   `pro.duration_days` ni o'zgartirsa, obuna har oy pul yechib boshqa muddat
   bergan bo'lardi. Bunday holatda bir martalik to'lovga qaytiladi va sabab
   logga yoziladi.


---

## Yo'lda topilgan yashirin nuqsonlar

Bularning hech biri qidirilmagan edi — har biri boshqa ish paytida ochildi.
Uchalasi ham **integratsiya** nuqsoni: qismlar to'g'ri, ulanish noto'g'ri.

1. **`purchased_paid_media` handleri hech qachon ishlamasdi.** Kontekst
   middleware faqat `message` va `callback_query` ga ulangan edi, ya'ni
   handler `container` olmasdi va birinchi haqiqiy Stars sotuvida yiqilardi —
   daromad yozilmasdan. `chat_join_request` ni ulaganda ochildi (`a3ef9a6`).

2. **`sponsors` routeri shaxsiy chatdagi yangilanishlarni yutib yuborardi.**
   U `common` dan oldin ulanadi va `my_chat_member` handleri filtrsiz edi —
   bloklashni kuzatuvchi handler hech qachon chaqirilmasdi (`2f716e2`).

3. **Kanal qo'shishda hech qanday tekshiruv yo'q edi.** Noto'g'ri `chat_id`
   yoki admin bo'lmagan bot bazaga tushsa, `getChatMember` "chat not found"
   beradi va **hech kim** hech narsa yuklay olmaydi. Bunday holatda
   `my_chat_member` ham kelmaydi, ya'ni o'z-o'zidan tuzalmaydi (`ee7c752`).

5. **Kutish xabarini yangilash butun yuklashni yiqitardi.** Telegram matn
   va klaviatura aynan bir xil bo'lsa `edit_text` ni xato bilan rad etadi.
   `_set_notice` aynan shu uchun yozilgan, lekin **to'qqizta** boshqa chaqiruv
   uni chetlab o'tardi — jumladan fayl allaqachon yuklab bo'lingandan keyin
   ishlaydigani. Yangi test tugmani bosganda ochildi (`36bf738`).

4. **`/help` foydalanuvchiga `{platforms}` so'zini ko'rsatardi.** Xato
   xabarlarida bu `d30d343` da tuzatilgan edi, lekin `/help` handleri
   `container` olmasdi, ya'ni ro'yxatni to'ldiradigan joyi yo'q edi.
   Sabab ikki qavatli: `get()` handler **umuman** parametr bermasa
   shablonni o'z holicha qaytarardi, `str.format()` esa notanish kalitni
   **xato bermasdan** joyida qoldiradi. Ikkala yo'l ham jim edi — shuning
   uchun 1033 test ham ko'rmadi. Jonli yuborish ko'rsatdi (`ade8ab7`).

   Endi tarjimon o'zi shikoyat qiladi: matnda jingalak qavs qolsa, kaliti
   bilan logga yoziladi (`89c1b4b`). Qolgan 48 ta shablonli satr o'zini
   o'zi ushlaydi — kimdir ekranni o'qib chiqishini kutmaydi.

Umumiy saboq: test serveri aynan biz kutgan narsani qaytaradi, shuning uchun
ulanish nuqsonini ko'rsatmaydi. Uchtasi **yangi handler qo'shilganda**,
to'rtinchisi **jonli yuborishda** ochildi — ikkinchisi endi testga aylandi
(`/start` va `/help` chiqishida jingalak qavs bo'lmasligi tekshiriladi).

---

## Rad etilgan

### C2. Ephemeral messages

Yuklovchi botning butun ma'nosi — faylni **olib qolish**. Uni o'chirib
yuborish mahsulotning asosiy va'dasiga qarshi ishlaydi. `docs/research/` dagi
17 ta raqobatchidan bittasi ham buni qilmaydi — bu tasodif emas.

Bepul foydalanuvchida o'chirib PRO'da qoldirish varianti ham rad etildi:
botni almashtirish narxi nolga teng, o'nlab bir xil bot bor, va bunday cheklov
jazo bo'lib qabul qilinadi.

### B3. `giftPremiumSubscription` — tavsif noto'g'ri edi

Ro'yxatga "do'stingga PRO sovg'a qil" deb yozilgandi. Metod aslida
**Telegram Premium** sovg'a qiladi: `month_count` faqat 3/6/12, `star_count`
mos ravishda 1000/1500/2500 — va u **bizning** Stars balansimizdan yechiladi.
Ya'ni bu o'sish vositasi emas, ~$20 lik sovg'a byudjeti; balansimiz 0.

O'zimizning PRO'ni birovga sovg'a qilish — butunlay boshqa ish (Stars
invoice'ini boshqa `tg_id` ga bog'lash). Qilinmadi: pullik foydalanuvchi 0 ta,
va "do'stingni olib kel" turtkisini endi taklif tizimi (`0cf8fff`) qoplaydi.

### Ikki raqam bir-biriga mos kelmasligi — ataylab

Botni bloklagan foydalanuvchi admin panelidagi hisobdan chiqadi, lekin homiy
hisobotida obunachi bo'lib qolaveradi. Homiy **kanal obunachisini** sotib
oladi, bot foydalanuvchisini emas: odam kanalda qolgan va postlarni
ko'raveradi.

### TikTok

O'zbekistonda tarmoq darajasida bloklangan (o'lchandi: `tiktok.com` ulanmadi,
qolgan oltitasi 200/302 qaytardi). `hsm.sammu.uz` ham O'zbekistonda, ya'ni
serverga ko'chish buni hal qilmaydi. Proxy qo'shish hozircha rad etildi.

---

## Qolgan

| Nima | Holat |
| --- | --- |
| B3 — `giftPremiumSubscription` | **Rad etildi** — Telegram Premium sovg'a qiladi, bizning PRO'ni emas |
| `getStarTransactions` | Kutmoqda: admin panel daromadni o'z bazasidan va `getMyStarBalance` dan beryapti |
| Mini App (`setChatMenuButton`) | **Serverga ko'chishdan keyin** — barqaror HTTPS kerak, nsn-pc svet bilan o'chadi |
| C3 — Rich Messages | Kerakli qismi olindi: yig'iladigan sitata (`b78c2c7`). Qolgani estetik |
| D1 — TelePlay parallel yuklash | Lokal Bot API serveridan keyingi qadam |
| D2 — VectorGuard ko'p-bot | Oq-yorliq sotuvi bo'lsa kerak bo'ladi |
| D3 — tgplatform homiy kabineti | Homiylar soni 3–5 taga yetgach |
| D4 — tezkinobot `core/` ajratish | Mini App qo'shilganda |
| D5 — StoryFetchBot | **Qaror qabul qilindi**: muzlatiladi, alohida qoladi |
| Click / Payme | MChJ yoki YaTT yo'q |

---

## Jonli tasdiqlangan (2026-09-06)

Bitta yuborish A guruhining hammasini bir vaqtda ko'rsatdi: `video_cover`
YouTube posteri bilan to'ldi, `show_caption_above_media: true`, sarlavha
caption boshida, o'lchamlar 1280×720, `effect_id` qaytdi. Sifat pickerida
`1080p · ⭐ 15 Stars` pullik yo'lga ketdi, qolganlari bepul qoldi. Admin
paneli haqiqiy Stars balansini va auditoriya kesimlarini berdi. Loglar toza.

`/help` da nosozlik bo'limi yig'iladigan sitatada keladi (`expandable: true`)
va platformalar ro'yxati to'liq to'ldiriladi. Oltita ekran — `/start`,
`/help`, `/pro`, `/tarix`, `/sozlamalar`, `/taklif` — ketma-ket aylanib
chiqildi: logda bitta ham shablon ogohlantirishi yoki xato yo'q.

`start_timestamp` ni Telegram javobda qaytarmaydi — u parser darajasida
tekshirildi (`?t=142` va `?t=2m22s` ikkalasi ham 142 soniya).

---

**Eng muhimi o'zgarmadi:** foydalanuvchi 3 ta, homiy 0 ta. Bo'g'iz kodda emas,
sotuvda. Bugungi ish birinchi homiy kelganda **nima ko'rsatishni** va **nima
va'da qilishni** tayyorladi, xolos.
