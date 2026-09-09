# Miqyos: 1 000 000 foydalanuvchida nima bo'ladi

2026-09-09 da o'lchandi. Sinov bazasi: **1 000 000 foydalanuvchi,
3 000 000 yuklash, 200 000 kesh yozuvi** (`scripts/scale_seed.py`),
o'lchov `scripts/scale_bench.py`.

Bu raqamlar taxmin emas — mashinada (i7-13700F, 31 GB, NVMe, MySQL 8.0)
haqiqiy xizmat kodi bilan olingan.

## Bardosh beradigan qism

| Amal | Kechikish |
| --- | --- |
| `get_or_create` — har yangilanishda | 3.3 ms |
| `media_cache` qidiruvi | 1.5 ms |
| `history()` — oddiy foydalanuvchi | 1.4 ms |
| `history()` — 5 000 yuklashli foydalanuvchi | 11.4 ms |
| **O'tkazuvchanlik** | **~1 100 so'rov/s** |

Indekslar yetarli: `users.tg_id`, `downloads(user_id, created_at)`,
`media_cache` identiteti, `users(language, is_blocked)`.

## Topilgan va tuzatilgan nuqson

`/reklama` menyusini ochish **33.4 soniya** davom etardi va jarayonni
196 MB dan **3 051 MB** ga o'stirardi: `audience_count()` butun
auditoriyani to'liq ORM obyektlari bilan yuklab, keyin `len()` olardi.
Telegram callback javobini ~10 soniya kutadi — ya'ni bir million
foydalanuvchida menyu **umuman ochilmasdi**, kichik serverda esa bot
o'ldirilardi.

Sanash bazaga o'tkazildi, tarqatish esa auditoriyani kalit bo'yicha
sahifalab bo'lak-bo'lak o'qiydi.

| | Oldin | Keyin |
| --- | --- | --- |
| `audience_count()` | 33 400 ms, +2 855 MB | **257 ms, +1 MB** |
| Birinchi 5 000 qabul qiluvchi | — | 72 ms, +7 MB |
| `language_counts()` | 326 ms (to'liq skan) | **134 ms** (qoplovchi indeks) |

## Server sozlamasi

`innodb_buffer_pool_size` **standart 128 MB** edi, ishchi to'plam esa
654 MB (`downloads` 481 + `users` 128 + `media_cache` 45) — 5 barobar
oshib ketgan, har so'rov diskka borardi. Bu mashinada 2 GB ga
ko'tarildi (`/etc/mysql/mysql.conf.d/tezsaver.cnf`); natijasi:
`get_or_create` 6.3 → 3.3 ms.

**Serverda bu qiymat qaytadan qo'yilishi kerak** — ajratilgan serverda
operativ xotiraning 50–70%.

## Ataylab qo'yilgan chegaralar

* `limits.global_concurrent_jobs = 8` — minglab bir vaqtdagi so'rovda
  8 tasi ishlanadi, qolgani «bot band» oladi. Bu himoya.
* Telegram bot uchun ~25–30 xabar/s → **1 000 000 ga tarqatish ~11 soat**.
* Har xabarda `last_seen_at` yoziladi: cho'qqida ~1 000 yozuv/s.

## Hali o'lchanmagani

* Redis (limitlar, FSM, kutish navbati) miqyosda alohida sinalmagan.
* Bir vaqtda 8 dan ortiq **haqiqiy** yuklash — disk va tarmoq bo'yicha.
* Bir necha bot nusxasi (gorizontal miqyoslash) umuman ko'rilmagan.
