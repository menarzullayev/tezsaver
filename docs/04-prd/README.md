# 04 — PRD (Product Requirements)

## Monetizatsiya — to'rt oqim

| # | Oqim | Kimdan | Mexanizm |
|---|---|---|---|
| 1 | **Homiy slot ijarasi** | kanal egalari | N kunlik slot uchun **bir marta** to'lov (ADR-002) |
| 2 | **PRO obuna** | foydalanuvchi | oylik, gate + reklama yo'q, to'liq funksiya |
| 3 | **Reklama** | reklama beruvchi | broadcast, cheklovsiz (ADR-014) |

> **Bir martalik skip olib tashlandi** (2026-09-04). Gate'ni chetlab o'tishning
> yagona yo'li — PRO obunasi.

### To'lov usullari

Stars, Click, Payme va P2P karta o'tkazmasi — barchasi.
P2P **qo'lda tasdiqlanadi** (ADR-015): foydalanuvchi chek suratini yuboradi,
admin ko'rib tasdiqlaydi.

> **⚠️ Telegram siyosati riski.** Bot ichida raqamli xizmat faqat Stars
> orqali sotilishi kerak. Aks holda bot mobil (iOS/Android) foydalanuvchilarga
> ko'rsatilmasligi mumkin — bu bozorning katta qismi.
>
> **Yumshatish:** bot ichida — faqat **Stars**. Click / Payme / P2P —
> **tashqi web sahifada** (Mini App emas, oddiy sayt), botdan havola bilan.
> Shunda ikkala kanal ham ishlaydi, siyosat buzilmaydi.
> Batafsil: `../professional-bot-arxitekturasi.md`

## Gate ekrani

Bir vaqtda **3 ta homiy kanal** ko'rsatiladi (ADR-012).

```
⚠️ Yuklash uchun obuna bo'ling:

  [ ➕ Kanal 1 ]
  [ ➕ Kanal 2 ]
  [ ➕ Kanal 3 ]
  [ ✅ Tasdiqlash ]
  [ 💎 PRO — gate va reklamasiz ]
```

**Obuna tekshiruvi:** har yuklashda `getChatMember`, natija Redis'da
**10 daqiqa** keshlanadi. Chiqib ketgan foydalanuvchi keyingi yuklashda
yana gate ko'radi — homiyga beriladigan hisobot shu tufayli haqiqiy bo'ladi.

**Majburiy talab:** so'rov callback'da saqlanadi
(`VERIFY:<platforma>:<media_id>`), obunadan yoki to'lovdan keyin media
**avtomatik** keladi. `@YuklaydiBot` xatosi (`NULL`) takrorlanmasin.

## Bepul va PRO (ADR-017, ADR-018)

| | Bepul | PRO |
|---|---|---|
| Barcha feature'lar (tarix, trim, karusel, sifat eslash) | ✅ | ✅ |
| Sifat | to'liq | to'liq |
| Kunlik yuklash | **N ta** | limitsiz |
| Parallel vazifa | **1 ta** | bir nechta |
| Homiy gate | bor | **yo'q** |
| Reklama | bor | **yo'q** |

PRO'ning asosiy qiymati — **limitsiz yuklash**, gate va reklamaning yo'qligi
esa qo'shimcha. Feature'lar bepul qolgani mahsulotning tavsiya qilinishini
ta'minlaydi (v1 metrikasi — gate oqimi, ADR-011).

## Platformalar (ADR-020)

Rasmiy va'da va sinovga kiradi: **YouTube, Instagram, TikTok, VK, Twitter/X,
Facebook, Pinterest**.

## Funksional talablar (v1.0 — hammasi birdan)

### Yuklash yadrosi
* Instagram (reel, post, **karusel — barcha elementlar**), TikTok
  (watermark'siz), YouTube (video + MP3), VK, Twitter/X, Facebook, Pinterest
* Havoladan avtomatik aniqlash, `/start` shart emas
* Sifat tanlash + **yuklashdan oldin hajm ko'rsatish**
* `file_id` keshi

### Chuqurlik feature'lari (differentsiator)
* **Yuklashlar tarixi** — ko'rish va bir bosishda qayta yuklash
* **Instagram karusel** — `media_group` sifatida barcha elementlar
* **Sifat eslab qolinishi** — bir marta tanlanadi, `/sozlamalar` da o'zgaradi
* **Video trim** — `00:30 → 01:15`, ffmpeg

### Kirish nuqtalari
* Shaxsiy chat, inline rejim, guruh, Telegram Business

### Til
O'zbek (lotin), rus, ingliz — to'liq i18n.
