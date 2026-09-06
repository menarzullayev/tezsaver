# `@SaveYoutubeBot` nega "millisoniyada" yuboradi

> O'lchandi 2026-09-07. Savol: bu bot videolarni qanday qilib darhol beradi?
> Javob: **bermaydi.** U oldin yuklangan faylni qayta ishlatadi.

## Tajriba

Ikkita YouTube havolasi yuborildi va javob vaqti hamda kelgan
faylning `date` maydoni solishtirildi. `date` — faylning Telegram
serverlariga **birinchi marta yuklangan** vaqti.

| | Mashhur (`dQw4w9WgXcQ`, ~1.6 mlrd ko'rish) | Noyob (`EV7Tlcc2g4k`, 201 ko'rish) |
| --- | --- | --- |
| Ma'lumot ekrani | **o'sha soniyada** (01:36:59 → 01:36:59) | **10 soniya** (01:37:59 → 01:38:09) |
| 360p video `date` | **2019-08-08 02:45:25** | **2026-09-07 01:38:53** |
| Nima bo'ldi | Hech narsa yuklanmadi | Haqiqiy yuklash, ~12 soniya |

Mashhur videoning fayli Telegram'da **2019-yildan beri** turibdi va menga
2026-yilda `file_id` orqali havola qilib berildi. Noyob video esa aynan
o'sha daqiqada yuklandi.

## Ya'ni

Tezlik arxitekturadan emas, **kesh tegishidan** keladi. Bot profilida
ko'rinadi: `active_users_count: 860415`. Shuncha foydalanuvchi bilan har
qanday ommabop videoni allaqachon kimdir so'ragan bo'ladi, ya'ni keyingi
har bir odam uchun u "millisoniyada" keladi.

Bu bizda **allaqachon bor** (`media_cache` + `file_id`). Farq kodda emas,
foydalanuvchi sonida: 3 ta va 860 000 ta.

## Ikkita amaliy kuzatuv

**1. `editMessageMedia` — bitta xabar.** Bot ma'lumot kartochkasini
(rasm + sifatlar ro'yxati) yuboradi, sifat bosilgach **o'sha xabarni**
videoga aylantiradi. Yangi xabar chiqmaydi. Biz esa kutish xabarini
alohida tahrirlab, videoni alohida yuboramiz.

**2. Sifat bo'yicha qat'iy siyosat.** Ikkala videoda ham bir xil:

| Sifat | Yo'l |
| --- | --- |
| 360p, 480p, 720p, MP3, preview | `callback_data` — bot chat ichida yuboradi |
| 144p, 240p, 1080p, 2K, transkript | **Mini App** havolasi (`t.me/saveyoutubebot/main?startapp=…`) |

Ya'ni faqat uchta o'rta sifat oldindan tayyorlanadi; qolgani Mini App
backend'ida talab bo'yicha generatsiya qilinadi. Shu chatda 754 MB lik
fayl ham kuzatildi — demak ular ham 50 MB chegarasidan chiqqan
(lokal Bot API yoki MTProto).

Bu ADR-004 dagi qarorimizni tasdiqlaydi: Mini App katta fayl muammosini
hal qilmaydi, uni o'z serveringizga ko'chiradi.
