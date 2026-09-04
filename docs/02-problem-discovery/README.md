# 02 — Problem Discovery

## Muammo

O'zbek Telegram bozorida media yuklovchi botlar ko'p (bitta foydalanuvchining
dialoglarida **29 tasi** topildi), lekin ularning barchasi bir xil darajada
to'xtab qolgan: havola → video. Undan nariga hech biri o'tmagan.

## Kuzatilgan foydalanuvchi og'riqlari

Sinov davomida bevosita o'lchangan (`docs/research/bot-testlari.md`):

| # | Og'riq | Dalil |
|---|---|---|
| 1 | Gate so'rovni yo'qotadi | `@YuklaydiBot` → `s_check:ig:NULL`, havolani qayta yuborish kerak |
| 2 | Kontent ichida kazino/VPN reklamasi | `@ttsavebot` tarixida 8+ reklama, `@TopSaverBot` video ustidan |
| 3 | Karuseldan faqat 1 rasm keladi | barcha sinalgan botlarda |
| 4 | Har safar sifat qayta so'raladi | `@Gozilla_bot`, `@SaveYoutubeBot` |
| 5 | Yuklanganni topib bo'lmaydi | hech birida tarix yo'q |
| 6 | Boshqa botga yo'naltirish | `@tele_story_bot` → `@get_insta_story_bot` |
| 7 | Til aralashmasi | kirill/rus/o'zbek bir botda |

## Kim uchun

* **Birlamchi:** o'zbek tilli Telegram foydalanuvchisi, Instagram reel va
  TikTok'ni telefonga saqlaydi, kuniga 1-10 marta.
* **Ikkilamchi (to'lovchi mijoz):** Telegram kanal egasi — obunachi sotib
  oladi. Bu bizning **asosiy daromad manbaimiz**, foydalanuvchi emas.
