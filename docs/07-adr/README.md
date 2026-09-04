# 07 — Architecture Decision Records

Qarorlar 2026-09-04 dagi sessiyada qabul qilindi.

| ADR | Qaror | Holat |
|---|---|---|
| 001 | Pozitsiya: funksional chuqurlik | ✅ qabul qilindi |
| 002 | Majburiy obuna — asosiy biznes modeli | ✅ qabul qilindi |
| 003 | To'rt to'lov usuli (Stars/Click/Payme/P2P) | ✅ qabul qilindi, riski bor |
| 004 | Bot + Mini App (50 MB yechimi) | ✅ qabul qilindi |
| 005 | Redis + worker navbat | ✅ qabul qilindi |
| 006 | Faqat o'z yt-dlp, fallback yo'q | ✅ qabul qilindi, riski bor |
| 007 | Homiy tizim: qo'lda → self-service | ✅ qabul qilindi |
| 008 | i18n: uz + ru + en | ✅ qabul qilindi |
| 009 | v1.0 — hammasi birdan | ✅ qabul qilindi, riski bor |

---

## ADR-002 — Majburiy obuna asosiy biznes modeli sifatida

**Kontekst.** 17 raqobatchidan 6 tasi gate qo'yadi. Odatda bu foydalanuvchi
tajribasi uchun xarajat deb qaraladi.

**Qaror.** Gate — mahsulotning o'zi. Kanal egalari obunachi uchun pul to'laydi,
foydalanuvchi esa obuna bo'ladi **yoki** to'lab skip qiladi.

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
