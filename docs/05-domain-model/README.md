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

`MediaCache` — loyihaning yuragi. Kalit: `(platform, media_id, quality)`.

### Mijoz (homiy) tomoni

| Entiti | Vazifasi | Muhim maydonlar |
|---|---|---|
| `Sponsor` | To'lovchi mijoz | `name`, `contact` |
| `SponsorChannel` | Targ'ib qilinadigan kanal | `sponsor_id`, `chat_id`, `title`, `invite_link` |
| `Placement` | **Slot ijarasi** | `channel_id`, `starts_at`, `ends_at`, `fee`, `slot_no`, `status` |
| `SubEvent` | Obuna hodisasi — **faqat hisobot** | `placement_id`, `user_id`, `first_seen_at` |

**Hisob-kitob modeli (ADR-002).** Homiy `N` kunlik slot uchun **bir marta**
to'laydi. Nechta obunachi kelgani narxga ta'sir qilmaydi — `SubEvent` faqat
**hisobot** uchun yoziladi.

> Obunani baribir hisoblash shart: *"30 kunda 1 247 obunachi oldingiz"* —
> bu slotni uzaytirishga ko'ndiradigan yagona argument. Homiy nima olganini
> bilmasa, ikkinchi marta sotib olmaydi.

Bir vaqtda faol `Placement` soni — **3 ta** (`slot_no` 1..3, ADR-012).

### To'lov

| Entiti | Vazifasi | Muhim maydonlar |
|---|---|---|
| `Payment` | Har qanday to'lov | `user_id`/`sponsor_id`, `provider`, `amount`, `currency`, `status`, `external_id` |

`provider`: `stars` \| `click` \| `payme` \| `p2p_card`.

## Muhim invariantlar

1. Kesh yozuvi **hech qachon o'chirilmaydi** — `file_id` abadiy (agar
   Telegram faylni o'chirmasa). Yaroqsiz `file_id` da qayta yuklanadi.
2. `SubEvent` bir foydalanuvchi + bir `Placement` uchun **bir marta** yoziladi
   (hisobotda takror bo'lmasin).
3. Obuna holati Redis'da 10 daqiqa keshlanadi — bazada saqlanmaydi, chunki
   u tez eskiradi.
4. PRO obunasi faol bo'lsa, gate mantiqi umuman ishga tushmaydi.
