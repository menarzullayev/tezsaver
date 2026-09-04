# 04 — PRD (Product Requirements)

## Monetizatsiya — to'rt oqim

| # | Oqim | Kimdan | Mexanizm |
|---|---|---|---|
| 1 | **Homiy kanal obunasi** | kanal egalari | asosiy daromad: obunachi sotiladi |
| 2 | **PRO obuna** | foydalanuvchi | oylik, gate + reklama yo'q, to'liq funksiya |
| 3 | **Bir martalik skip** | foydalanuvchi | Stars, bitta yuklash uchun |
| 4 | **Reklama** | reklama beruvchi | broadcast |

### To'lov usullari

Stars, Click, Payme va P2P karta o'tkazmasi — barchasi.

> **⚠️ Telegram siyosati riski.** Bot ichida raqamli xizmat faqat Stars
> orqali sotilishi kerak. Aks holda bot mobil (iOS/Android) foydalanuvchilarga
> ko'rsatilmasligi mumkin — bu bozorning katta qismi.
>
> **Yumshatish:** bot ichida — faqat **Stars**. Click / Payme / P2P —
> **tashqi web sahifada** (Mini App emas, oddiy sayt), botdan havola bilan.
> Shunda ikkala kanal ham ishlaydi, siyosat buzilmaydi.
> Batafsil: `../professional-bot-arxitekturasi.md`

## Gate ekrani — uchta yo'l

```
⚠️ Yuklash uchun quyidagilardan birini tanlang:

  [ ➕ Kanalga obuna bo'lish ]      — bepul
  [ ⭐ 5 Stars — bir marta skip ]   — shu yuklash uchun
  [ 💎 PRO 30 kun ]                  — gate + reklama yo'q
```

**Majburiy talab:** so'rov callback'da saqlanadi
(`VERIFY:<platforma>:<media_id>`), obunadan yoki to'lovdan keyin media
**avtomatik** keladi. `@YuklaydiBot` xatosi (`NULL`) takrorlanmasin.

## Funksional talablar (v1.0 — hammasi birdan)

### Yuklash yadrosi
* Instagram (reel, post, **karusel — barcha elementlar**), TikTok
  (watermark'siz), YouTube (video + MP3)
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
