# 07 — Architecture Decision Records

Qarorlar 2026-09-04 dagi sessiyada qabul qilindi.

| ADR | Qaror | Holat |
|---|---|---|
| 001 | Pozitsiya: funksional chuqurlik | ✅ qabul qilindi |
| 002 | Majburiy obuna: **slot ijarasi** (CPA emas) | ✅ yangilandi 2026-09-04 |
| 003 | To'rt to'lov usuli (Stars/Click/Payme/P2P) | ✅ qabul qilindi, riski bor |
| 004 | **Lokal Bot API server** (50 MB yechimi) | ✅ qayta ko'rildi 2026-09-04 |
| 005 | Redis + worker navbat | ✅ qabul qilindi |
| 006 | Faqat o'z yt-dlp, fallback yo'q | ✅ qabul qilindi, riski bor |
| 007 | Homiy tizim: qo'lda → self-service | ✅ qabul qilindi |
| 008 | i18n: uz + ru + en | ✅ qabul qilindi |
| 009 | v1.0 — hammasi birdan | ✅ e'tiroz bildirildi, **bekor qilindi** |
| 010 | nsn-pc → server: birinchi homiy to'lovi | ✅ qabul qilindi |
| 011 | v1 metrikasi — gate oqimi, baza chuqurlikka tayyor | ✅ qabul qilindi |
| 012 | Gate'da 3 ta homiy kanal | ✅ e'tiroz bildirildi, **bekor qilindi** |
| 013 | Bir martalik skip yo'q — faqat PRO | ✅ qabul qilindi |
| 014 | Reklama cheklovsiz (A1 ongli qabul) | ✅ e'tiroz bildirildi, **bekor qilindi** |
| 015 | P2P — qo'lda tasdiqlash | ✅ e'tiroz bildirildi, **bekor qilindi** |
| 016 | Navbat: `arq` | ✅ qabul qilindi |
| 017 | Barcha feature'lar bepul; PRO = gate/reklama/limit yo'q | ✅ qabul qilindi |
| 018 | Bepulda kunlik limit + 1 parallel vazifa | ✅ qabul qilindi |
| 019 | Admin: v1 Telegram bot, v2 web | ✅ qabul qilindi |
| 020 | 7 platforma rasmiy va'da bilan | ✅ e'tiroz bildirildi, **bekor qilindi** |
| 021 | "Fayl sifatida yuborish" v1 ga kirmaydi | ❌ **rad etildi** 2026-09-08 |
| 022 | Guruhda avtomatik yuklash + guruh limiti | ✅ qabul qilindi 2026-09-10 |
| 023 | TikTok o'chiq qoladi (geo-blok) | ✅ qabul qilindi 2026-09-10 |

---

## ADR-002 (yangilandi) — Majburiy obuna: slot ijarasi modeli

**Kontekst.** 17 raqobatchidan 6 tasi gate qo'yadi. Odatda bu foydalanuvchi
tajribasi uchun xarajat deb qaraladi.

**Qaror.** Gate — mahsulotning o'zi. Kanal egasi **N kunlik slot** uchun bir
marta to'laydi; nechta obunachi kelgani narxga ta'sir qilmaydi (CPA emas,
vaqt ijarasi). Foydalanuvchi obuna bo'ladi yoki PRO oladi.

**Nima uchun CPA emas.** Obunachi uchun to'lov modeli churn qayta tekshiruvi,
balans yechish va nizolarni talab qiladi. Slot ijarasi bularning barchasini
olib tashlaydi va hisob-kitobni bitta `Placement` yozuviga keltiradi.

**Oqibatlari.**
* ✅ Ikki tomonlama daromad: mijozdan (obunachi) va foydalanuvchidan (skip)
* ✅ Gate'ni yumshatish uchun turtki bor — skip sotiladi
* ⚠️ Birinchi tajriba gate bilan boshlanadi → konversiyani kuzatish shart
* **Majburiy:** so'rov callback'da saqlanadi, obunadan keyin avtomatik keladi

## ADR-003 — To'rt to'lov usuli

**Kontekst.** Telegram raqamli xizmat uchun faqat Stars'ni talab qiladi;
buzilsa bot mobil foydalanuvchilarga ko'rsatilmasligi mumkin.

**Qaror.** Barcha to'rt usul qo'llab-quvvatlanadi.

**Yumshatish (majburiy).** Bot ichida — faqat Stars invoice. Click / Payme /
P2P — tashqi web sahifada, botdan havola orqali. Bu siyosatni buzmaydi.

**Oqibatlari.**
* ✅ Mahalliy to'lov odatlariga mos (Click/Payme O'zbekistonda keng)
* ⚠️ P2P karta — qo'lda tasdiqlash, firibgarlik va soliq masalalari
* ⚠️ Tashqi sahifa — qo'shimcha komponent (domen, SSL, callback)

## ADR-006 — Faqat o'z yt-dlp, fallback yo'q

**Qaror.** Tashqi API (savevid.net kabi) ishlatilmaydi.

**Oqibatlari.**
* ✅ Nol tashqi xarajat, to'liq nazorat
* ⚠️ Instagram/TikTok ekstraktori buzilsa — bot to'xtaydi
* ~~**Majburiy:** kunlik smoke-test va yt-dlp avtoyangilanish~~ —
  **2026-09-05 da bekor qilindi.** Kunlik tekshiruv o'chirildi; risk
  yumshatilmagan holda ochiq qoldi (`10-operations`).

## ADR-009 — v1.0 hammasi birdan

**Qaror.** Bosqichma-bosqich emas, to'liq qamrov bilan chiqiladi.

**Oqibatlari.**
* ✅ Bir marta to'liq mahsulot
* ⚠️ Uzoq muddat, oraliqda foydalanuvchi fikri yo'q
* ⚠️ Narxlash va gate konversiyasi real ma'lumotsiz taxmin qilinadi


## ADR-004 (qayta ko'rildi) — Lokal Bot API server, Mini App emas

**Avvalgi qaror.** Bot + Mini App (`@SaveYoutubeBot` naqshi).

**Nima uchun o'zgardi.** Mini App katta fayl muammosini **hal qilmaydi, uni
ko'chiradi**: faylni baribir o'z serveringizdan HTTP orqali berish kerak.
Ustiga qo'shiladi: frontend loyihasi, TMA `initData` autentifikatsiyasi,
domen, SSL va fayl serveri. Lokal Bot API server esa bitta konteyner va
hamma narsa Telegram ichida qoladi.

**Qaror.** `telegram-bot-api` o'zimiz hostlaymiz → 2 GB gacha fayl.

**Oqibatlari.**
* ✅ Frontend loyihasi v1 dan chiqadi — eng ko'p to'xtab qoladigan qism
* ✅ Kod sodda: `send_video` odatdagidek ishlaydi
* ⚠️ RAM ~1 GB va fayl uchun disk kerak (nsn-pc: 2026-09-08 da 24 GB bo'sh)
* ⚠️ Bot token lokal serverga bog'lanadi — `logOut` qilib ko'chirish kerak

Mini App v2 da qoladi: yuklashlar tarixi UI va mijoz kabineti uchun.

## ADR-010 — nsn-pc dan ko'chish triggeri

**Kontekst.** Tekshirildi (2026-09-04): root 366 GB, **88% band** (44 GB bo'sh);
`redis-server` o'rnatilmagan; `ffmpeg` 6.1.1 mavjud. Mashina Kali bilan
dual-boot.

**Qaror.** Bepul sinov davrida nsn-pc yetarli. **Birinchi homiy to'lovidan
oldin** alohida serverga ko'chiriladi.

**Sabab.** Mijozdan pul olingan lahzadan bu SLA bo'ladi. Qayta yuklash,
Kali'ga o'tish yoki diskning to'lishi daromadni to'xtatadi va pul qaytarish
majburiyatini keltiradi. Trigger oldindan belgilangani uchun ko'chish
birinchi uzilishdan keyin emas, undan oldin bajariladi.

## ADR-011 — v1 metrikasi: gate oqimi, baza chuqurlikka tayyor

**Kontekst.** Pozitsiya funksional chuqurlik, lekin daromad homiylardan
keladi va ular **hajm** uchun to'laydi. O'lchangan foydalanuvchi sonlari:
`@TopSaverBot` 1 076 877 (chuqurlik yo'q), `@YuklaydiBot` 587 849 (chuqurlik
yo'q, gate'i buzuq), `@SaveYoutubeBot` 866 320 (chuqurlik bor). Top-3 dan
ikkitasida chuqurlik yo'q — bu bozorda hajm feature'dan emas, tarqatishdan
keladi.

**Qaror.** v1 ning asosiy metrikasi — **gate oqimi va konversiyasi**.
Chuqurlik feature'lari quriladi (ADR-009 bo'yicha hammasi birdan), lekin
ma'lumotlar modeli va prioritet gate halqasiga qaratiladi. `Download` tarixi
birinchi kundanoq yoziladi, UI keyin kuchaytiriladi.

## ADR-009 (yangilandi) — v1.0 hammasi birdan

**CTO e'tirozi.** Kod nol holatida (`app/` da 3 ta fayl, handler va model
yo'q) 24 ta ishni birdan qilish taklif qilindi, holbuki biznes modelining
kalit raqami — gate konversiyasi — o'lchanmagan taxmin. Agar u kutilgandan
past chiqsa, homiy billing tizimi, admin panel va 4 to'lov integratsiyasi
yolg'on asosga qurilgan bo'ladi.

**Natija.** E'tiroz **bekor qilindi** (2026-09-04). To'liq qamrov bilan
davom etiladi.

**Qayd etilgan risk.** Gate konversiyasi va narxlash real ma'lumotsiz
tanlanadi; xato aniqlansa qayta ishlash hajmi katta bo'ladi.


## ADR-012 — Gate'da 3 ta homiy kanal

**CTO e'tirozi.** O'lchangan raqobatchilar 1 ta (`@YuklaydiBot` 588k,
`@vedioyuklarobot`) yoki 2 ta (`@tisavebot`, `@Tele_Save_Bot`, `@YTfinderbot`)
kanal ko'rsatadi. Uchtadan keyin foydalanuvchi ko'p hollarda botni tashlab
ketadi — bu homiyning ham obunachisini kamaytiradi va slot narxini tushiradi.

**Natija.** E'tiroz **bekor qilindi**. 3 ta slot.

**Qayd etilgan risk.** Gate konversiyasi pasayishi mumkin. `slot_no` maydoni
borligi uchun sonni keyinchalik kamaytirish oson — konversiya o'lchangach
qayta ko'rilsin.

## ADR-013 — Bir martalik skip yo'q

**Qaror.** Gate'ni chetlab o'tishning yagona yo'li — PRO obunasi.

**Oqibatlari.**
* ✅ `SkipPass` entitisi va bir martalik to'lov oqimi kerak emas
* ✅ Daromad barqaror (obuna), prognoz qilish oson
* ⚠️ Impuls to'lov kanali yo'q — konversiya faqat PRO orqali

## ADR-014 — Reklama cheklovsiz

**CTO e'tirozi.** `docs/research/tezsaver-features.md` da A1 anti-naqsh
o'zimiz yozganmiz: kontent ichida kazino/VPN reklamasi (`@ttsavebot`,
`@TopSaverBot` da o'lchangan). Uni qabul qilish "toza brend" pozitsiyasini
yo'qotadi.

**Natija.** E'tiroz **bekor qilindi**. Cheklov yo'q.

**Asos (foydalanuvchi tomonidan).** `@TopSaverBot` shu model bilan
1 076 877 foydalanuvchiga yetgan — model bozorda ishlayapti.

**Qayd etilgan risk.** A1 anti-naqshi ongli ravishda qabul qilindi.

## ADR-015 — P2P karta: qo'lda tasdiqlash

**CTO e'tirozi.** Click va Payme allaqachon karta to'lovini qonuniy va
avtomatik solishtirish bilan beradi. P2P ~2-3% komissiyani tejaydi, lekin
24/7 qo'lda ish, soxta chek va soliq muammosini keltiradi.

**Natija.** E'tiroz **bekor qilindi**. P2P qoladi, chek surati + admin
tasdig'i bilan.

**Qayd etilgan risk.** To'lov tasdig'i inson vaqtiga bog'liq bo'ladi;
foydalanuvchi darhol kutadi. Kechikish PRO konversiyasini pasaytirishi mumkin.


## ADR-017 / ADR-018 — Bepul feature'lar + kunlik limit

**CTO e'tirozi (ADR-017 ga).** Agar barcha feature'lar bepul bo'lsa, PRO'ning
yagona qiymati "bezovta qilmaslik" bo'lib qoladi — oylik to'lov uchun zaif
sabab.

**E'tiroz hal bo'ldi.** ADR-018 bilan birgalikda PRO aniq qiymat oladi:
**limitsiz yuklash**. Bepul foydalanuvchida kuniga `N` ta yuklash va bir
vaqtda 1 ta faol vazifa. Shunday qilib feature'lar bepul qoladi (mahsulot
tavsiya qilinadi, hajm o'sadi — ADR-011 metrikasi), monetizatsiya esa hajmga
bog'lanadi.

**ADR-018 ning ikkinchi sababi — operatsion himoya.** `@download_it_bot` o'z
e'lonida yozgan: foydalanuvchilarning 0.5% i umumiy yukning 20% ini bergan.
Bizda fallback yo'q (ADR-006), bitta mashina va disk 94% band — limitsiz
bepul yuklash birinchi abuzchida butun xizmatni to'xtatadi.

## ADR-019 — Admin: v1 Telegram bot, v2 web

**Qaror.** v1 da admin panel bot ichida (homiy qo'shish, slot boshqarish,
P2P chek tasdiqlash). Web panel v2 da, Mini App va mijoz kabineti bilan birga.

**Sabab.** Frontend loyihasi v1 dan chiqadi (ADR-004 bilan bir xil mantiq).
P2P tasdiqlash telefondan bajarilishi kerak — Telegram buni tabiiy beradi.

## ADR-020 — 7 platforma rasmiy va'da bilan

**Qaror.** YouTube, Instagram, TikTok, VK, Twitter/X, Facebook, Pinterest —
hammasi rasmiy ro'yxatda va sinaladi.

**CTO e'tirozi.** ADR-006 bo'yicha ekstraktor fallback'i yo'q. Har qo'shimcha
platforma kunlik smoke-test'ni kengaytiradi va buzilganda endi bu **va'da
buzilishi** bo'ladi, "qo'llab-quvvatlanmaydi" emas. Yengilroq variant taklif
qilingandi: uchtasini va'da qilib, qolganini "bonus, kafolatsiz" deb berish.

**Natija.** E'tiroz **bekor qilindi**.

**Qayd etilgan risk.** Smoke-test 7 platformani qamrashi shart
(`10-operations`); bittasi buzilsa foydalanuvchi oldida javobgarlik bor.

## ADR-021 — "Fayl sifatida yuborish" v1 ga kirmaydi

**Qaror.** Media faqat o'z turida yuboriladi: video — video, audio — audio.
`sendDocument` orqali "siqilmagan asl fayl" varianti taklif qilinmaydi.

**Sabab — o'lchangan, taxmin emas.** `file_id` tur bilan bog'langan. Video
uchun olingan `file_id` ni `sendDocument` ga uzatsak, Telegram
`wrong file identifier` bilan rad etadi (2026-09-07 da tekshirildi). Ya'ni
kesh bu yo'lni umuman qo'llab-quvvatlamaydi: har bir "fayl sifatida" so'rovi
manbadan **to'liq qayta yuklash va qayta yuborish** degani.

**Oqibatlari.**
* ✅ `media_cache` bitta turdagi yozuv bilan qolaveradi — ikkinchi, hujjat
  turidagi kesh qatlami kerak emas
* ✅ Disk hisobi o'zgarmaydi: 2 GB lik fayl uchun ikkinchi marta joy
  ajratilmaydi (`10-operations` dagi hisob shunga tayanadi)
* ⚠️ Telegram video transkodlashi tufayli yuzaga keladigan sifat yo'qolishi
  hal qilinmagan holicha qoladi
* ⚠️ Qaytadan ko'rilsa, u PRO imkoniyati bo'lishi kerak: qayta yuklash narxi
  bepul foydalanuvchida qoplanmaydi

**Qayd etilgan risk.** Bu imkoniyat ba'zi raqobatchilarda bor. Foydalanuvchi
so'rovi kelsa qaror qayta ko'riladi — lekin narx yuqoridagi o'lchovga
tayanadi, qaytadan tekshirish shart emas.

## ADR-022 — Mehmon rejimi: guruhlarda ishlash gate modeliga zid

**Holat:** qabul qilindi 2026-09-10.

**Kontekst.** Bot API 10.0 (2026-05-08) **mehmon rejimini** qo'shdi: bot
o'zi a'zo bo'lmagan chatda xabar olishi va javob berishi mumkin
(`supports_guest_queries`, `getMe` da qaytadi). Guruhda kimdir havola
tashlasa, TezSaver uni qo'shilmasdan yuklab bera oladi.

Bu tarqalish uchun kuchli kanal: bot bitta guruhda ishlatilsa, uni
o'nlab odam ko'radi va shaxsiy chatga o'tadi.

**Gate texnik jihatdan ishlaydi.** 2026-09-10 da tekshirildi: gate
`DownloadService.execute()` ichida majburlanadi (`download_service.py`),
handler'da emas. Ya'ni so'rov qaysi yo'ldan kelmasin — shaxsiy chat,
guruhdagi `/dl`, mehmon so'rovi — gate baribir qo'llanadi va u xabar
yozgan **odamga** tegishli (`user.tg_id`), guruhga emas. Kunlik limit
ham shunday.

**Haqiqiy muammo — konversiya, texnika emas.** Guruhda gate ekrani
ko'rinadi, lekin u yerda obuna bo'lish tajribasi boshqacha: odam guruh
oqimida "obuna bo'ling" xabarini oladi, tugma bosadi, kanalga o'tadi va
guruhga qaytadi. Shaxsiy chatdagi oqimga qaraganda tashlab ketish
ehtimoli yuqori — va bu o'lchanmagan.

Ikkinchi savol — auditoriya. Guruhda ishlatadigan odam shaxsiy chatga
umuman kelmasligi mumkin; u holda homiyga sotiladigan "bot
foydalanuvchisi" soni guruh trafigidan o'smaydi.

**Ko'rib chiqilgan variantlar.**

1. **Guruhda gate'siz, bepul.** Tarqalish maksimal, homiy auditoriyasi
   yo'qoladi. Faqat brend uchun ishlaydi.
2. **Guruhda faqat PRO foydalanuvchilarga.** Gate saqlanadi, lekin
   guruhda "sizda PRO yo'q" javobi shovqin bo'ladi.
3. **Guruhda kesh hit'lar bepul, yangi yuklash shaxsiy chatda.** Kesh
   arzon (1.2 ms, tarmoq yo'q), ya'ni bepul berish xarajat emas. Yangi
   yuklash uchun bot shaxsiy chatga havola beradi — o'sha yerda gate
   ishlaydi. Tarqalish ham, daromad ham saqlanadi.
4. **Umuman yoqmaslik.**

**Nima kerak qarorga.** Guruhdan kelgan foydalanuvchi shaxsiy chatga
o'tish ehtimoli. Bu o'lchanmagan va taxmin qilib bo'lmaydi — sinov
kerak: mehmon rejimini bitta sinov guruhida yoqib, konversiyani
kuzatish.

**Diqqat — bayroqlar allaqachon yoqilgan.** `getMe` 2026-09-10 da
shuni qaytardi:

```
can_join_groups: True
supports_guest_queries: True
can_read_all_group_messages: True
```

Ya'ni bot guruhga qo'shila oladi va mehmon so'rovlarini qabul qiladi.
Kod bunga qisman tayyor: `handle_link` faqat `ChatType.PRIVATE` da
ro'yxatga olingan, ya'ni guruhdagi oddiy havolaga javob bermaydi;
`/dl` esa **ataylab** guruhda ham ishlaydi (`handle_dl_command`).

Uchinchi bayroq esa nomuvofiqlik: `handle_dl_command` docstring'i
"maxfiylik rejimi yoqiq qoladi" deydi, lekin
`can_read_all_group_messages: True` — u **o'chiq**. Bot guruhdagi har
bir xabarni oladi (ishlatmasa ham). Buni @BotFather'dan yoqish kerak —
Bot API'da metod yo'q.

**Qaror.** Guruhda havola ko'rinsa bot uni **avtomatik** yuklab beradi —
`/dl` yozish shart emas. Uchta narsa saqlanadi:

1. **Gate to'liq ishlaydi.** U `DownloadService.execute()` ichida, ya'ni
   guruhda ham qo'llanadi va xabar yozgan odamga tegishli.
2. **Shaxsiy kunlik limit ham** — o'sha odamga.
3. **Guruhga alohida chegara** — `limits.group_daily_downloads`
   (standart 30). Bitta faol guruh butun quvvatni egallab olmasin;
   chegara tugasa bot shaxsiy chatga yo'naltiradi.

Guruhdagi javob so'rovga bog'lanadi (`reply`), toki oqimda kimga
tegishli ekani ko'rinsin.

**Nima uchun to'liq avtomatik, kesh-only emas.** Kesh-only variant
xarajatni cheklardi, lekin foydalanuvchi uchun kutilmagan bo'lardi:
bitta havola ishlaydi, boshqasi "shaxsiy chatga o'ting" deydi va farqi
ko'rinmaydi. Chegara esa aniq va tushunarli.

**Maxfiylik rejimi ataylab o'chiq qoladi.** Avval uni yoqish tavsiya
qilingandi, lekin tekshiruv buni rad etdi: `ContextMiddleware`
**inner** middleware (`observer.middleware()`, `outer_middleware()`
emas), ya'ni u faqat handler filtri mos kelganda ishlaydi. Havolasiz
guruh xabari hech qanday DB operatsiyasiga olib kelmaydi — u shunchaki
tashlab yuboriladi. Privacy o'chiq bo'lgani esa avtomatik yuklash uchun
**shart**: yoqilsa bot guruhdagi havolalarni umuman ko'rmaydi.

---

## ADR-023 — TikTok o'chiq qoladi

**Kontekst.** `platforms.enabled` da TikTok yo'q, holbuki kod uni to'liq
qo'llab-quvvatlaydi: `url_parser.py:52` beshta domenni taniydi va
`QUALITY_FORMATS` unga ham tegishli. Sabab hech qayerda yozilmagan edi,
ya'ni keyingi o'qiyotgan odam buni unutilgan sozlama deb o'ylashi mumkin.

**O'lchov (2026-09-10, jonli baza).** TikTok'ga **4 urinish, 0
muvaffaqiyat**: uchtasi `extract_failed`, bittasi `error.network`. Boshqa
platformalarda muvaffaqiyat 64–73%.

**Qaror.** TikTok `platforms.enabled` dan tashqarida qoladi. Sabab
texnik emas — **TikTok O'zbekistonda bir necha yildan beri
bloklangan**, ya'ni bot turgan tarmoqdan unga umuman chiqib bo'lmaydi.
yt-dlp yangilash ham, cookie ham buni tuzatmaydi.

**Qachon qaytariladi.** Loyiha egasining sharti: bot boshqa mamlakatdagi
tarmoqdan ishlaydigan bo'lsa. U holda `platforms.enabled` ga `tiktok`
qo'shiladi (admin panel orqali, kod o'zgarmaydi) va oldin
`pytest -m network` bilan haqiqiy havola sinaladi.

**Nima uchun kod olib tashlanmaydi.** Parser va sifat jadvali qolaveradi:
ular boshqa platformalar bilan bir xil yo'ldan o'tadi, olib tashlash
esa qaytarishni qimmat qilardi. `platforms.enabled` bitta sozlama —
qaytarish bir bosish.

**Foydalanuvchi nima ko'radi.** `help.text` da allaqachon yozilgan:
"TikTok O'zbekistonda ishlamasligi mumkin". O'chirilgan platformaga
havola yuborilsa bot buni aniq aytadi (`test_disabled_platform.py`).
