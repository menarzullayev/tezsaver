# Bot API imkoniyatlari: tarix va TezSaver'dagi holati

2026-09-10 da tuzildi. Manba —
[rasmiy changelog](https://core.telegram.org/bots/api-changelog),
xotiradan emas: model bilimi kesim sanasida qotib qoladi, API esa har
oyda o'zgaradi.

**Hozirgi holat:** aiogram `3.31.0` = **Bot API 10.3** (2026-08-24,
eng oxirgi). Ya'ni kutubxona yangi — masala imkoniyatlardan
foydalanishda.

## Tarix — davrlar bo'yicha

### 2015–2019: asoslar

Inline rejim, klaviaturalar, media albomlar, kanalga pin, caption'da
formatlash, Login Widget, Telegram Passport, MarkdownV2, ichma-ich
`MessageEntity`, `file_unique_id`, animatsiyali stikerlar, standart chat
ruxsatlari, Polls 2.0, `setMyCommands`, `dice`.

Bularning deyarli hammasi bugungi botning kundalik quroli. TezSaver ham
shu qatlamda yashaydi.

### 2020–2022: platformaga aylanish

| Versiya          | Nima qo'shdi                                                                                                                          |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| 5.x              | Yaxshilangan taklif havolalari, ovozli chatlar, **o'z serverida Bot API**, bot egaligini o'tkazish, `ChatMemberUpdated`, Payments 2.0 |
| 6.0              | **Web Apps** (Mini App), standart admin huquqlari                                                                                     |
| 6.1              | Telegram Premium, ochiq `join request`, biriktirma menyusi                                                                            |
| 6.3 (2022-11-05) | **Guruhlarda mavzular** (forum topics)                                                                                                |
| 6.4 (2022-12-30) | Klaviatura barqarorligi, media spoyler                                                                                                |

TezSaver ikkitasidan foydalanadi: **o'z Bot API serveri** (fayl chegarasi
50 MB → 2000 MB) va **join-request gate**.

### 2023: reaksiyalar va javoblar

| Versiya | Sana      | Nima qo'shdi                                                                                                                                               |
| ------- | --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 6.5     | 02-03     | Klaviaturadan foydalanuvchi/chat so'rash, **granular media ruxsatlari**                                                                                    |
| 6.6     | 03-09     | Tilga qarab bot tavsifi, stiker kalit so'zlari                                                                                                             |
| 6.7     | 04-21     | Inline natijadan Web App, tilga qarab bot nomi                                                                                                             |
| 6.8     | 08-18     | Story forward, kanal so'rovnomasi ovoz beruvchilari                                                                                                        |
| 6.9     | 09-22     | Story huquqlari, Web App bulut xotirasi                                                                                                                    |
| **7.0** | **12-29** | **Reaksiyalar**, **Replies 2.0** (chatlar aro javob), havola ko'rinishini sozlash, blok-iqtibos, ko'p xabarni birdan o'chirish/yuborish, boost va giveaway |

TezSaver 7.0 dan **reaksiya** (`set_message_reaction` — yuklash tugagach
qo'yiladi) va **havola ko'rinishi** (`link_preview_options`) ni oladi.

### 2024: Stars va pullik media

| Versiya  | Sana      | Nima qo'shdi                                                                                                                     |
| -------- | --------- | -------------------------------------------------------------------------------------------------------------------------------- |
| 7.1      | 02-16     | Story huquqlari, boost xabarnomasi                                                                                               |
| 7.2      | 03-31     | **Biznes akkauntlar** (`business_connection_id`)                                                                                 |
| 7.3      | 05-06     | Biznes xabarlarida markup, so'rovnoma entity'lari                                                                                |
| **7.4**  | **05-28** | **Telegram Stars to'lovi (`XTR`)**, **xabar effektlari**, caption'ni media ustida ko'rsatish                                     |
| 7.5      | 06-18     | Stars tranzaksiyalari API'si                                                                                                     |
| **7.6**  | **07-01** | **`sendPaidMedia`** — Stars evaziga media sotish                                                                                 |
| 7.7      | 07-07     | `RefundedPayment`                                                                                                                |
| 7.8      | 07-31     | Main Mini App, biznes story                                                                                                      |
| **7.9**  | **08-14** | Super-kanallar, **`createChatSubscriptionInviteLink`** (Stars bilan takrorlanuvchi obuna), pullik reaksiyalar                    |
| 7.10     | 09-06     | Mini App ikkilamchi tugmalari                                                                                                    |
| **7.11** | **10-31** | **`CopyTextButton`** — matnni nusxalash tugmasi, **pullik broadcast**                                                            |
| **8.0**  | **11-17** | **Stars obunasi** (bosqichli), to'liq ekran Mini App, uy ekraniga yorliq, **sovg'alar**, emoji status, Mini App'dan fayl yuklash |
| 8.1      | 12-04     | Nanostar, hamkorlik dasturi                                                                                                      |

TezSaver bu davrdan eng ko'pini oladi: **Stars to'lovi**, **`sendPaidMedia`**,
**Stars obunasi** (`edit_user_star_subscription`), **`refund_star_payment`**,
**`get_my_star_balance`**, **xabar effektlari**, **caption media ustida**.

### 2025: sovg'alar, cheklistlar, biznes

| Versiya | Sana      | Nima qo'shdi                                                                                         |
| ------- | --------- | ---------------------------------------------------------------------------------------------------- |
| 8.2     | 01-01     | Foydalanuvchi/chat tasdiqlash                                                                        |
| 8.3     | 02-12     | Kanalga sovg'a, video muqovasi va boshlanish vaqti                                                   |
| **9.0** | **04-11** | Biznes akkauntni boshqarish, Stars o'tkazmasi, **story joylash**, Mini App xotirasi                  |
| 9.1     | 07-03     | **Cheklistlar**, sovg'ani yangilash/qayta sotish, so'rovnomada 12 variant, `getMyStarBalance`        |
| 9.2     | 08-15     | Cheklist vazifalari, kanalga to'g'ridan-to'g'ri xabar                                                |
| **9.3** | **12-31** | **Shaxsiy chatda mavzular**, **`sendMessageDraft`** (oqim bilan javob), sovg'alar API'si kengaytmasi |

### 2026: AI oqimi va mehmon rejimi

| Versiya  | Sana      | Nima qo'shdi                                                                                                             |
| -------- | --------- | ------------------------------------------------------------------------------------------------------------------------ |
| 9.4      | 02-09     | Premium egasi bo'lgan bot **custom emoji** yuboradi, shaxsiy chatda mavzular, profil rasmi metodlari                     |
| **9.5**  | **03-01** | **`sendMessageDraft` barcha botlarga**, `date_time` entity, a'zoga teg qo'yish, tugmada custom emoji                     |
| 9.6      | 04-03     | **Boshqariladigan botlar** (bot bot yaratadi), so'rovnomada 10+ yangilik                                                 |
| **10.0** | **05-08** | **Mehmon rejimi** — bot a'zo bo'lmagan chatda javob bera oladi, reaksiyani o'chirish, so'rovnomada media, jonli suratlar |
| **10.1** | **06-11** | **Rich Messages** — strukturali matn va **AI javobini oqim bilan berish**, join-request so'rovlari                       |
| 10.2     | 07-14     | `InputRichMessageMedia`, `InputRichBlock` sinflari, **Communities**                                                      |
| **10.3** | **08-24** | Rich message'da tugmalar, yoyiluvchi iqtibos, hujjat; efemer xabarlar; o'chirilgan tugmalar                              |

## TezSaver'da nima ishlatiladi

Kod bo'yicha sanaldi (`grep` + `aiogram.__api_version__`):

**Ishlatilgan:** `sendPaidMedia`, `allow_paid_broadcast`,
`message_effect_id`, `link_preview_options`, `custom_emoji_id`,
`show_caption_above_media`, `set_message_reaction`,
`refund_star_payment`, `get_my_star_balance`,
`edit_user_star_subscription`, `create_invoice_link`, `copy_message`,
`send_media_group`, `set_my_commands`, `set_my_name`,
`set_my_description`, `set_my_short_description`,
`set_my_default_administrator_rights`, **`CopyTextButton`** (taklif
havolasini nusxalash), o'z Bot API serveri, join-request gate.

**Ishlatilmagan:** `sendMessageDraft`, Rich Messages, shaxsiy chatda
mavzular, mehmon rejimi, cheklistlar, jonli suratlar, boshqariladigan
botlar, biznes akkauntlar, sovg'alar,
`createChatSubscriptionInviteLink`, story joylash, Mini App,
`ReplyParameters` (chatlar aro javob), `InputPollOption` (so'rovnoma).

## Qaysilari TezSaver uchun ma'noli

Media yuklovchi bot uchun har bir imkoniyat bir xil qimmatga ega emas.
Quyida faqat **ishlatilmaganlari** baholanadi.

### Kuchli nomzodlar

**Shaxsiy chatda mavzular (9.3/9.4).** Bot foydalanuvchi chatida
`createForumTopic` bilan mavzu ochadi. TezSaver'da hamma narsa bitta
oqimda: yuklashlar, tarix, sozlamalar, PRO, reklama. Mavzular ularni
ajratadi. Egasi mavzu yaratishni @BotFather orqali cheklashi mumkin.

### Allaqachon bor

**`sendMessageDraft` (9.3/9.5)** — yuklash jarayoni endi shu orqali
ko'rsatiladi (`app/modules/download/presentation/handlers.py`, `ui.progress_draft` bilan
o'chiriladi). Ilgari progress `edit_message_text` bilan yangilanardi: har
yangilanish chat tarixida qolardi va Telegram tahrir chegarasiga urilardi.
Draft esa "yozmoqda" pufagida native animatsiya beradi; server uni rad
etsa oddiy xabarga qaytiladi.

`CopyTextButton` (7.11) — taklif havolasi ekranida ishlatiladi
(`invite_keyboard`). Yuklash natijasiga qo'shish ko'rib chiqildi va
tashlandi: manba havolasini foydalanuvchining o'zi yuborgan, ya'ni uni
qaytarib nusxalash tugmasi ortiqcha.

### Ehtiyotkorlik talab qiladiganlar

**Mehmon rejimi (10.0).** Bot a'zo bo'lmagan chatda javob bera oladi —
viral tarqalish uchun kuchli.

Tekshirildi: bayroqlar **allaqachon yoqilgan** (`getMe` →
`supports_guest_queries: True`, `can_join_groups: True`), va gate
texnik jihatdan guruhda ham ishlaydi, chunki u
`DownloadService.execute()` ichida majburlanadi, handler'da emas.
Ochiq savol — konversiya: guruh oqimida "obuna bo'ling" ekrani shaxsiy
chatdagidek ishlaydimi. O'lchanmagan. ADR-022 ga qarang.

`can_read_all_group_messages: True` (maxfiylik rejimi o'chiq) —
**ataylab**. Avval uni yoqish tavsiya qilingandi, lekin tekshiruv
ko'rsatdi: `ContextMiddleware` inner middleware, ya'ni havolasiz guruh
xabari hech qanday DB operatsiyasiga olib kelmaydi. Privacy o'chiq
bo'lishi esa guruhda avtomatik yuklash uchun shart (ADR-022).

**`createChatSubscriptionInviteLink` (7.9).** Kanalga Stars bilan
takrorlanuvchi obuna. TezSaver'ning homiy modeliga to'g'ridan-to'g'ri
mos kelmaydi (homiy to'laydi, foydalanuvchi bepul kiradi), lekin PRO
uchun muqobil kanal bo'lishi mumkin.

### Hozircha ma'nosizlar

Rich Messages (AI javob oqimi uchun — bizda AI matn oqimi yo'q),
cheklistlar, jonli suratlar, boshqariladigan botlar, biznes akkauntlar,
sovg'alar, story joylash. Mini App v2 rejasida turibdi.

## Qoida

Bu hujjat eskiradi. Bot API'ga tegadigan har qanday aniq fakt — versiya,
metod nomi, chegara, narx — javobga kirishdan **oldin**
[changelog](https://core.telegram.org/bots/api-changelog) dan
tekshirilsin. Bu sessiyada `allow_paid_broadcast` ning kirish sharti
(10 000 Stars) aynan shunday aniqlandi va u qarorni o'zgartirdi.
