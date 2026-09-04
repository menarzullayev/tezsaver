# 03 — Market Research

To'liq tadqiqot alohida fayllarda:

* [`../research/botlar-inventarizatsiya.md`](../research/botlar-inventarizatsiya.md)
  — 29 ta bot, metodika
* [`../research/bot-testlari.md`](../research/bot-testlari.md)
  — 17 ta bot end-to-end sinovi, o'lchangan natijalar
* [`../research/tezsaver-features.md`](../research/tezsaver-features.md)
  — 31 feature, 6 anti-naqsh
* [`../professional-bot-arxitekturasi.md`](../professional-bot-arxitekturasi.md)
  — platforma cheklovlari, 38 manba

## Uch asosiy topilma

1. **`file_id` keshi hukmron.** `@MixSaverBot` va `@TopSaverBot`
   `file_unique_id` si **aynan bir xil** — bitta faylni ulashadi. Kesh
   ixtiyoriy emas.
2. **Majburiy obuna — biznes, xarajat emas.** 17 botdan 6 tasi gate qo'yadi.
   Bu obunachi sotish xizmati.
3. **50 MB muammosi bozorda Mini App bilan hal qilingan.**
   `@SaveYoutubeBot` (866k) kichik sifatlarni bot orqali, 1080p ni
   `?startapp=p_v_1080p__<id>` orqali beradi.
   Biz bu naqshni **rad etdik** — u faylni baribir o'z serveringizdan HTTP
   orqali berishni talab qiladi va ustiga frontend loyihasi qo'shadi.
   Qaror: lokal Bot API server (ADR-004).
