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
* **Majburiy:** kunlik smoke-test va yt-dlp avtoyangilanish (`10-operations`)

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
* ⚠️ RAM ~1 GB va fayl uchun disk kerak (nsn-pc: 44 GB bo'sh)
* ⚠️ Bot token lokal serverga bog'lanadi — `logOut` qilib ko'chirish kerak

Mini App v2 da qoladi: yuklashlar tarixi UI va mijoz kabineti uchun.

## ADR-010 — nsn-pc dan ko'chish triggeri

**Kontekst.** Tekshirildi: root 366 GB, **88% band** (44 GB bo'sh);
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
