# 05 — Domain Model

## Yondashuv

Homiy kanallar tizimi **bosqichma-bosqich**: v1 da boshqaruv admin panel
orqali qo'lda, lekin **ma'lumotlar modeli birinchi kundanoq self-service
uchun to'g'ri loyihalanadi**. v2 da faqat mijoz kabineti UI si qo'shiladi —
baza qayta yozilmaydi.

## Asosiy entitilar

### Foydalanuvchi tomoni

| Entiti | Vazifasi | Muhim maydonlar |
|---|---|---|
| `User` | Telegram foydalanuvchisi | `tg_id`, `lang`, `default_quality`, `created_at` |
| `Download` | Bitta yuklash so'rovi | `user_id`, `platform`, `media_id`, `quality`, `status`, `file_id` |
| `MediaCache` | `file_id` keshi | `platform`, `media_id`, `quality`, `file_id`, `size`, `hits` |
| `Subscription` | PRO obuna | `user_id`, `plan`, `starts_at`, `expires_at`, `payment_id` |
| `SkipPass` | Bir martalik skip | `user_id`, `download_id`, `payment_id`, `used_at` |

`MediaCache` — loyihaning yuragi. Kalit: `(platform, media_id, quality)`.

### Mijoz (homiy) tomoni

| Entiti | Vazifasi | Muhim maydonlar |
|---|---|---|
| `Sponsor` | To'lovchi mijoz | `name`, `contact`, `balance` |
| `SponsorChannel` | Targ'ib qilinadigan kanal | `sponsor_id`, `chat_id`, `title`, `is_active` |
| `Campaign` | Kampaniya | `channel_id`, `budget`, `price_per_sub`, `spent`, `status` |
| `SubEvent` | Obuna hodisasi (billing) | `campaign_id`, `user_id`, `verified_at`, `charged` |

`SubEvent` — hisob-kitobning asosi: foydalanuvchi kanalga obuna bo'lgani
tasdiqlanganda yoziladi va mijoz balansidan `price_per_sub` yechiladi.

### To'lov

| Entiti | Vazifasi | Muhim maydonlar |
|---|---|---|
| `Payment` | Har qanday to'lov | `user_id`/`sponsor_id`, `provider`, `amount`, `currency`, `status`, `external_id` |

`provider`: `stars` \| `click` \| `payme` \| `p2p_card`.

## Muhim invariantlar

1. Kesh yozuvi **hech qachon o'chirilmaydi** — `file_id` abadiy (agar
   Telegram faylni o'chirmasa). Yaroqsiz `file_id` da qayta yuklanadi.
2. `SubEvent` bir foydalanuvchi + bir kampaniya uchun **bir marta** yoziladi
   (takroriy hisob yo'q).
3. PRO obunasi faol bo'lsa, gate mantiqi umuman ishga tushmaydi.
