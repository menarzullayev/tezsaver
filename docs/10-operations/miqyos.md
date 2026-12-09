# Miqyos: 10 000 000 foydalanuvchi, 100 000 000 fayl

2026-09-10 da o'lchandi. Sinov bazasi: **10 000 000 foydalanuvchi,
30 000 000 yuklash, 30 000 000 kesh yozuvi** (`scripts/scale_seed.py`),
o'lchov `scripts/scale_bench.py`.

Raqamlar taxmin emas: shu mashinada (i7-13700F, 31 GB, NVMe, MySQL
8.0.46, buffer pool 12 GB) **haqiqiy xizmat kodi** bilan olingan — SQL
qo'lda yozilmagan, `app/modules/*/infrastructure/*` chaqirilgan.

## Nishon bu mashinaga sig'maydi

Qator narxi o'lchandi (1M qatorlik kalibratsiya, indekslar bilan):

| Jadval        | Bayt/qator | Nishonda | Hajm       |
| ------------- | ---------- | -------- | ---------- |
| `users`       | 154        | 10M      | 1.5 GB     |
| `downloads`   | 187        | 100M+    | 18.2 GB    |
| `media_cache` | 265        | 100M     | 25.9 GB    |
|               |            | **jami** | **~59 GB** |

Bo'sh joy 50 GB edi, shuning uchun foydalanuvchilar soni nishonning
o'zida to'ldirildi, `downloads`/`media_cache` esa 30M da o'lchanib 100M
ga ekstrapolyatsiya qilindi.

**«100M noyob fayl» `media_cache` ni anglatadi. `downloads` undan
ko'p bo'ladi:** har takroriy so'rov ham yozuv yaratadi. 1.5M kunlik faol
foydalanuvchi × 60 kun × 2 yuklash ≈ **180M qator** (34 GB). Ya'ni
haqiqiy ehtiyoj 59 GB emas, **75+ GB** — indekslardan tashqari.

## Bardosh beradigan qism

Oddiy foydalanuvchi oqimi miqyosdan deyarli ta'sirlanmaydi:

| Amal                                    | 30M yuklashda  |
| --------------------------------------- | -------------- |
| `cache.lookup` — har yuklashda          | **1.2 ms**     |
| `history()` — oddiy foydalanuvchi       | **1.4 ms**     |
| `get_or_create` — har xabarda           | 6.9 ms         |
| `cache.store` — yangi fayl              | 5.7 ms         |
| `audience_page()` — 1000 qabul qiluvchi | 14.7 ms        |
| 50 parallel oqim                        | **567 oqim/s** |

`media_cache` ning `(platform, media_id, quality, item_index, is_paid)`
unique indeksi `EXPLAIN` da `type=const` beradi — 30M qatorda ham **0
qator skan qilinadi**. B-daraxt chuqurligi 30M dan 100M ga o'tganda
ko'pi bilan bitta pog'ona o'sadi, ya'ni bu raqamlar 100M da ham qoladi.

## Topilgan va tuzatilgan nuqsonlar

### `/stats` — 133 soniya

Panel `TIMEOUT (>120 s)` bergan edi. So'rovlarni ajratib o'lchaganda:

| So'rov            | 30M da      | Sabab                                           |
| ----------------- | ----------- | ----------------------------------------------- |
| `platforms TOP-5` | 36.5 s      | `GROUP BY` + filesort, 14.9M qator              |
| `peak_hours`      | 31.7 s      | `EXTRACT(HOUR …)` — funksiya ustidan `GROUP BY` |
| `downloads_week`  | 29.0 s      | `created_at` hech bir indeksda yo'q             |
| `downloads_today` | 28.7 s      | shu sabab                                       |
| qolgan 9 ta       | 6.9 s       |                                                 |
| **JAMI**          | **132.8 s** | 100M da ~440 s                                  |

Telegram callback javobini ~10 soniya kutadi — ya'ni panel umuman
ochilmasdi.

**Uch yechim o'lchandi:**

| yo'l                            | vaqt       | izoh                                              |
| ------------------------------- | ---------- | ------------------------------------------------- |
| indekslar bilan jonli hisoblash | 53.7 s     | hali ham chegaradan oshadi                        |
| taxminiy `COUNT` + indeks       | 23.3 s     | son aniq emas (0.9% xato)                         |
| **`stats_snapshot` jadvali**    | **0.2 ms** | ✅ tanlandi                                       |
| Redis keshi                     | 0.1 ms     | birinchi so'rov baribir 54 s, restartda yo'qoladi |

Tanlangan yo'l: kunlik tozalash taymeri `OverviewService.refresh()` ni
chaqiradi va natijani `stats_snapshot` ga yozadi. Panel
`collect()` orqali o'qiydi — scale bazada **0.6 ms**.

Muhim tafsilot: `collect()` **o'lchangan vaqt bo'yicha** tanlaydi. Oxirgi
hisoblash `ui.stats_live_max_seconds` (standart 3) dan tez bo'lgan bo'lsa
jonli hisoblanadi — shunda kichik o'rnatishda panel har doim yangi
bo'ladi. Aks holda nusxa qaytariladi va uning yoshi ekranda ko'rinadi.

### Reklama segmenti — 61 soniya

`Segment.apply` `downloads` ustidan `IN (SELECT DISTINCT user_id …)`
qilardi. To'rt variant o'lchandi:

| variant                     | platforma  | 7 kunda faol |
| --------------------------- | ---------- | ------------ |
| `IN (SELECT DISTINCT)`      | 61.4 s     | 23.9 s       |
| `EXISTS`                    | 57.6 s     | 23.7 s       |
| **aniq `JOIN`**             | **25.6 s** | **4.4 s**    |
| oldindan hisoblangan jadval | 18.6 s     | 4.3 s        |

`EXISTS` deyarli hech narsa bermadi: MySQL 8 uni ham, `IN` ni ham bir
xil semi-join'ga (`FirstMatch`) aylantiradi. Aniq `JOIN` esa
optimizatorni guruhlangan hosila jadval yo'liga majburlaydi.

Oldindan hisoblangan `user_platforms` jadvali atigi 27% tezroq, lekin
758 MB (100M da ~2.5 GB), 257 s qurish va yozuv yo'liga doimiy
sinxronlash talab qiladi — arzimaydi.

Xizmat kodi bilan tasdiqlangan natija:

| Segment              | Oldin  | Keyin      |
| -------------------- | ------ | ---------- |
| `platforma=youtube`  | 61.4 s | **10.8 s** |
| `7 kunda faol`       | 23.9 s | **5.3 s**  |
| hamma / til bo'yicha | 1.9 s  | 2.2 s      |

`platforma` hali ham 10 soniyadan oshadi. 100M da segment sonini
**sinxron ko'rsatib bo'lmaydi** — bu ochiq band.

### `len(audience())` — 28 GB xotira

Yuk sinovlari tugagach ochiq bandlarni yopishda topildi va bu eng
og'iri bo'ldi. To'rtta admin ekrani auditoriya **sonini** ko'rsatardi,
lekin uni shunday olardi:

```python
audience = len(await container.broadcast.audience())
```

`audience()` esa butun auditoriyani `User` obyektlari bilan xotiraga
tortadi. 2M lik segmentda o'lchandi:

| | vaqt | xotira |
| --- | --- | --- |
| `audience_count()` | 13.7 s | **+1 MB** |
| `len(audience())` | **152.8 s** | **+6 129 MB** |

9.4M lik to'liq auditoriyada bu **~12 daqiqa va ~28 GB** — ya'ni admin
`/reklama` menyusini ochishi botni OOM bilan o'ldirardi.

Bu 1M o'lchovida topilgan `audience_count()` nuqsonining aynan o'zi: o'sha
paytda xizmat tuzatilgan, lekin chaqiruvchilardagi `len(audience())`
naqshi qolib ketgan edi. `audience_size()` qo'shildi va to'rtala joy
unga o'tkazildi.


### `purge_expired` — ikkita nuqson

**Xotira.** Mos keluvchi barcha yozuvlarni ORM obyekti sifatida o'qib,
keyin bittalab o'chirardi. 30M yozuvning 24% i muddatini o'tkazgan edi —
100M li bazada bu bir necha GB. Endi bo'laklab
(`_PURGE_BATCH = 10 000`).

**Mezon.** `created_at` bo'yicha o'chirardi, indeks esa `last_used_at`
da: `EXPLAIN` `type=ALL`, har bo'lakda 23.7M qator skan. `last_used_at`
ga o'tkazildi — semantikasi ham to'g'riroq (kesh uchun "shuncha kun
ishlatilmagan" degani "shuncha kun oldin yaratilgan" dan mantiqiyroq),
va `_is_expired()` ham shu ustunga o'tkazildi. Batafsil raqamlar
quyidagi yuk sinovlari bo'limida.

### `broadcast_deliveries` cheksiz o'sardi

Har kampaniya har qabul qiluvchi uchun bitta qator yozadi: 10M
auditoriyada ≈ **1.5 GB**, oyiga 4 kampaniya = 6 GB. Hech narsa uni
o'chirmasdi. Qo'shildi: `purge_old_deliveries` +
`ads.delivery_retention_days` (standart 90 kun) + `created_at` indeksi
(usiz tozalashning o'zi to'liq skan qilardi).

### Redis'da chegara yo'q edi

`maxmemory = 0`, `maxmemory-policy = noeviction`. Ya'ni Redis xotira
tugaguncha o'sardi va OOM-killer uni o'ldirardi; bot esa Redis'siz na
limitni, na gate'ni tekshira oladi.

O'lchandi (200 000 kalitlik namuna, `redis:7`):

| Kalit                       | Bayt/kalit | Yashash muddati | 10M da                 |
| --------------------------- | ---------- | --------------- | ---------------------- |
| `limit:daily:{u}:{kun}`     | 103        | yarim tungacha  | 982 MB                 |
| `ads:sent_week:{u}:{hafta}` | 103        | **7 kun**       | 982 MB                 |
| `gate:member:{kanal}:{u}`   | 111        | 600 s           | kanal soniga ko'payadi |
| `limit:jobs:{u}`            | 100        | 27 s            | kam                    |

Qo'yildi: `maxmemory 2gb`, siyosat **`volatile-lru`**. `allkeys-lru`
emas: `gate:shown`, `gate:passed`, `cache:hits`, `cache:misses` da TTL
yo'q va ular admin paneli hisoblagichlari — `volatile-lru` faqat
muddatli kalitlarni siqib chiqaradi.

### `cache.ttl_days` standarti 0 edi

Ya'ni kesh hech qachon tozalanmasdi va 100M yozuvda 26 GB gacha
o'sardi. Standart 365 ga ko'tarildi.

## Indekslar

| Indeks                        | Jadval      | Qurish (30M) |
| ----------------------------- | ----------- | ------------ |
| `(status, created_at)`        | `downloads` | **147 s**    |
| `(platform, status, user_id)` | `downloads` | 135 s        |
| `(status, platform)`          | `downloads` | 100 s        |
| `(is_blocked, last_seen_at)`  | `users`     | 32 s         |

Natija:

| So'rov            | Oldin     | Keyin         |      |
| ----------------- | --------- | ------------- | ---- |
| `downloads_today` | 28 674 ms | **59 ms**     | 486× |
| `downloads_week`  | 29 043 ms | **418 ms**    | 69×  |
| `users_active`    | 1 120 ms  | **114 ms**    | 10×  |
| `platforms TOP-5` | 36 492 ms | 4 663 ms      | 7.8× |
| `peak_hours`      | 31 658 ms | 8 207 ms      | 3.9× |
| `top_errors`      | 1 528 ms  | **2 688 ms**  | ✗    |
| `aud: platforma`  | 48 455 ms | **71 304 ms** | ✗    |

**Indeks har doim ham yordam bermaydi.** Ikkita so'rov yomonlashdi —
optimizator yangi indeksni noto'g'ri tanladi. Shu sababli migratsiyaga
faqat `(status, created_at)` kiritildi (486× foyda), qolganlari emas.

Narxi: `downloads` indeks hajmi 30M da 0.05 → 4.66 GB, ya'ni 100M da
~15 GB qo'shimcha disk.

## Ma'lumotlar bazasidan tashqaridagi chegaralar

### Broadcast — 4.6 kun

`MESSAGES_PER_SECOND = 25` (`app/modules/broadcast/infrastructure/pipeline/engine.py`) qattiq
yozilgan, sikl ketma-ket:

- 10M foydalanuvchiga tarqatish = 400 000 s = **111 soat = 4.6 kun**;
- har xabarga **2 DB yozuvi + 5 Redis so'rovi**.

Telegram bepul chegarasi 30 msg/s, ya'ni 25 **to'g'ri qiymat**.
Tezroq yuborish `allow_paid_broadcast` bilan mumkin, lekin:

|                | Talab                                                |
| -------------- | ---------------------------------------------------- |
| 1000 msg/s     | kamida **10 000 Stars** balansda                     |
| kengaytirilgan | **100 000 Stars + 100 000 oylik faol foydalanuvchi** |
| narx           | 30/s dan yuqorisi uchun **0.1 Stars/xabar**          |

10M ga tarqatish 1000 msg/s da 2.8 soat, lekin ~9.7M xabar × 0.1 =
**970 000 Stars ≈ $12 600** har kampaniya. Bepul yo'l tanlandi:
kampaniyani kunlarga bo'lib yuborish.

`ads.allow_paid_broadcast` sozlamasi bor, lekin u faqat API chaqiruviga
bayroq qo'shadi — `interval` o'zgarmaydi. Ya'ni hozir uni yoqish pul
sarflaydi, tezlik bermaydi. Ochiq band.

### Migratsiya jadvalni bloklaydi

30M qatorda indeks qurish 32–147 s, 100M da har biri **3–8 daqiqa**.
`ALTER TABLE ADD INDEX` MySQL 8 da onlayn, lekin oxirida qisqa metadata
qulfi oladi.

### Zaxira

1M qatorlik namunada `mysqldump | gzip -9` = 2.1 s, 15 MB. Sintetik
ma'lumot juda takrorlanuvchi — haqiqiy `file_id` lar tasodifiy va
deyarli siqilmaydi, shuning uchun bu **optimistik**. `zstd -3 -T4`
ikki barobar tez va uch barobar kichik chiqdi.

## Ataylab qo'yilgan chegaralar

- `limits.global_concurrent_jobs = 8` — minglab bir vaqtdagi so'rovda
  8 tasi ishlanadi, qolgani «bot band» oladi. Bu himoya.
- Har xabarda `last_seen_at` yoziladi: cho'qqida ~1 000 yozuv/s.

## Yuk sinovlari (2026-09-10, 16 ta senariy)

Sinov bazasi to'ldirilgan holida o'tkazilgan ikkinchi to'plam. Maqsad —
qolgan bo'g'ilish nuqtalarini topish.

### O'tkazuvchanlik va ulanish havzasi

`.env` dagi haqiqiy qiymatlar bilan (`DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=5`
— jami 15 ulanish):

| Bir vaqtdagi oqim | Jami | p95 | Xato | Oqim/s |
| --- | --- | --- | --- | --- |
| 10 | 40 ms | 32 ms | 0 | 247 |
| 100 | 146 ms | 129 ms | 0 | 686 |
| 500 | 704 ms | 668 ms | **0** | **710** |

500 parallel oqimda ham `pool_timeout` urib chiqmadi. O'tkazuvchanlik
~710 oqim/s da to'yinadi.

10M foydalanuvchida cho'qqi yuk taxminan 350 xabar/s bo'ladi (kunlik
faol 10%, har biri 3 xabar, cho'qqi o'rtachadan 10 barobar) — ya'ni
**haqiqiy chegara Telegram API (30 msg/s), ma'lumotlar bazasi emas**.

Boshqa o'lchovlar:

* `last_seen_at` yozuvi — **1 969 yozuv/s** turli qatorlarga, 3 973 bitta
  qatorga (u buffer pool'da qoladi). Qulf raqobati muammo emas.
* `limits.global_concurrent_jobs = 8` — 1000 bir vaqtdagi so'rovdan
  8 tasi o'tdi, 992 tasi 99 ms ichida rad etildi. Himoya mo'ljallanganidek.
* **Aralash yuk** — broadcast 25 msg/s sur'atida ketayotganda oddiy oqim
  2.6 → **6.5 ms** (2.5 barobar, lekin mutlaq qiymat sezilmaydi).

### Broadcast

* `audience_chunks` — 9.4M qabul qiluvchini to'liq o'qish **230 s**
  (40 794 qator/s), xotira **+6 MB**. Keyset sahifalash ishlaydi.
* `broadcast_deliveries` yozish — 132 103 qator/s.
* `purge_old_deliveries` — 61 778 qator/s, 10M da ~3 daqiqa.

**Topilgan nuqson — `export_csv`.** Butun natijani ORM qatorlari sifatida
o'qib, `io.StringIO` ga yig'ib, keyin handler `.encode()` qilardi — bir
xil ma'lumot xotirada uch nusxada. 1M yetkazish yozuvida **+429 MB**,
ya'ni 10M da ~4.3 GB: admin «CSV» tugmasini bosishi botni o'ldirardi.
372 MB natija Telegram chegarasidan ham oshardi.

Endi keyset bo'yicha vaqtinchalik faylga yoziladi va `FSInputFile` bilan
diskdan oqim orqali yuboriladi: shu 1M yozuvda **+8 MB** (10M da ~84 MB),
vaqt 6 → 7 s.

### Kesh yo'li

| Amal | Vaqt |
| --- | --- |
| `lookup_any` (inline, 15 s byudjet) | **1.4 ms** |
| `lookup_group` (karusel) | 0.5 ms |
| Redis `GET` (2M kalit bo'lganda) | 0.088 ms |
| Redis `INCR` | 0.047 ms |

Redis 2M kalitda 218 MB → 10M kalitda ~1 088 MB. Tezlik miqyosdan
ta'sirlanmaydi.

**Topilgan nuqson — `history()` `GROUP BY` bilan ishlardi.** Og'ir
foydalanuvchida (100 000 yuklash):

| yo'l | vaqt |
| --- | --- |
| `GROUP BY` + `offset 0` | 608.6 ms |
| `GROUP BY` + `offset 5000` | 594.4 ms |
| keyset, `GROUP BY`siz | 1.2 ms |

`GROUP BY platform, media_id, quality` takrorlarni yig'ish uchun kerak
edi (bir video ikki marta yuklansa tarixda bir marta ko'rinsin), lekin u
vaqtinchalik jadval va filesort talab qilardi — `EXPLAIN` `type=ALL`.

**Gibrid yechim tanlandi:** indeks bo'yicha o'qish
(`ix_downloads_user_created`, backward index scan) va takrorlarni
Python'da yig'ish. Sahifa to'lmasa oyna ikkilantiriladi
(`_HISTORY_OVERFETCH`). Natija:

| | Oldin | Keyin |
| --- | --- | --- |
| oddiy foydalanuvchi | 1.4 ms | **0.61 ms** |
| og'ir — 1-sahifa | 608.6 ms | **0.95 ms** |
| og'ir — `offset 5000` | 594.4 ms | 296 ms |

Takror yig'ish saqlanib qoldi (50 qator → 50 noyob kalit).

O'lchov paytida bir chalg'ituvchi raqam chiqdi: birinchi chaqiruv 13.4 ms
ko'rsatdi. Sabab `history()` emas, `SettingsService` ning birinchi
yuklanishi edi — sozlama keshi isigach 0.61 ms.

**`history_count()` butunlay olib tashlandi.** U ham `GROUP BY` qilardi
(302 ms) va har sahifada `history()` bilan birga chaqirilardi. Uning
o'rniga `history()` sahifadan bitta ortiq qator o'qiydi va `has_more`
bayrog'ini qaytaradi — qo'shimcha so'rov ham, qo'shimcha narx ham yo'q.

Uch muqobil o'lchandi va hech biri yetarli bo'lmadi:

| variant | vaqt | reja |
| --- | --- | --- |
| `GROUP BY` + `COUNT` (hozirgi) | 302 ms | `type=ALL` |
| `COUNT(DISTINCT …)` | 211 ms | `type=ref` |
| `LIMIT 1001` bilan chegaralash | 248 ms | `type=ALL` |

`LIMIT` yordam bermaydi: `GROUP BY` guruhlarni topish uchun baribir
hamma qatorni o'qiydi. Muammo so'rovda emas, savolning o'zida — "jami
nechta?" tabiatan butun to'plamni ko'rishni talab qiladi.

UI shunga moslandi: oxirgi sahifada son aniq (`7 / 7`), undan oldin
noma'lum (`3 / …`). Sahifa ochilishining to'liq narxi:

| | Oldin | Keyin |
| --- | --- | --- |
| oddiy foydalanuvchi | ~2 ms | **0.61 ms** |
| og'ir — 1-sahifa | ~911 ms | **1.00 ms** |
| og'ir — 5-sahifa | — | 2.97 ms |

**Topilgan nuqson — `purge_expired` mezoni.** U `created_at` bo'yicha
o'chirardi, indeks esa `last_used_at` da. `EXPLAIN` `type=ALL` berardi
va har 10 000 qatorlik bo'lakda 23.7M qator skan qilinardi: 7.2M yozuvni
olib tashlash **28 daqiqa** (4 289 qator/s).

`last_used_at` ga o'tkazildi — semantikasi ham to'g'riroq (kesh uchun
"shuncha kun ishlatilmagan" degani "shuncha kun oldin yaratilgan" dan
mantiqiyroq). `EXPLAIN` endi `type=range`, vaqt 19 daqiqa
(6 388 qator/s) — **atigi 1.5 barobar**. Indeks qatorni topishni
tezlashtiradi, o'chirishning fizik narxini emas: har qator uchun
clustered va ikkita ikkilamchi indeksdan olib tashlash kerak.

### Operatsion

| Amal | Natija |
| --- | --- |
| Zaxira (16 GB baza) | **82 s** → 1 556 MB, `gzip -t` toza |
| Tiklash (`users`, 10M qator) | **158 s**, qatorlar va 5 indeks aynan mos |
| → 70M qatorli to'liq baza | **~18 daqiqa** tiklash |

Assimetriya muhim: zaxira olish 13 barobar tez, tiklash sekin —
halokat rejasida bu ~18 daqiqalik uzilish.

**Buffer pool kutilgancha yordam bermaydi:**

| So'rov | 2 GB | 12 GB |
| --- | --- | --- |
| `overview.refresh()` | 24.9 s | 17 s |
| `audience_count` — hamma | 2.8 s | 1.9 s |
| `audience_count` — platforma | 8.7 s | 10.8 s |

2 dan 12 GB ga ko'tarish atigi ~1.4 barobar beradi: bu so'rovlar 14.9M
qatorni skan qiladi va ishchi to'plam (15 GB) hech qanday pool'ga
sig'maydi. **RAM sotib olish `/stats` muammosini hal qilmaydi** — shuning
uchun nusxa jadvali tanlangan.

Sovuq start ham muammo emas: MySQL qayta ishga tushgandan keyin birinchi
so'rov 15.6 ms, keyingilar 5.8 ms.

**Disk to'lganda** (299 MB qoldirilib sinaldi): o'qish ishlashda davom
etdi (10M qator sanaldi), yozish esa toza rad etildi —
`ERROR 1114: The table 'media_cache' is full`. MySQL to'xtamadi,
ma'lumot buzilmadi, bot xizmati `active` qoldi.

### Bajarilmagani

Haqiqiy Telegram serveri bilan **to'liq** broadcast oqimi (bir necha
million xabar) o'tkazilmadi — auditoriya o'qish va yetkazish yozuvi
alohida o'lchandi, tarmoq qismi esa taqlid qilindi.

## Keyingi qidiruv: naqshni izlash (2026-09-10)

`len(audience())` topilgach shu naqsh — **son kerak bo'lganda ro'yxat
yuklash** — butun kodda qidirildi. Boshqa nusxasi topilmadi, lekin
qidiruv uchta boshqa nuqsonni ochdi. Ikkitasi shu kunda yozilgan
kodning o'zida edi.

**`sweep_temp_files()` faqat ishga tushishda chaqirilardi.** Mantiq
shunday edi: crash bo'lsa systemd botni qayta ko'taradi va supurish
o'z-o'zidan bajariladi. Lekin u crash bo'lmagan holatni qoplamaydi —
yuklash `limits.job_timeout_seconds` bilan uzilsa yoki Telegram'ga
yuborish yiqilsa, yarim fayl qoladi va bot ishlashda davom etadi.
`limits.temp_file_max_age_hours` sozlamasi bor edi, lekin u restart
bo'lmaguncha hech qachon qo'llanmasdi. Endi kunlik tozalash taymeri ham
chaqiradi.

**`history()` oynasi chegarasiz ikkilanardi.** Takrorlarni Python'da
yig'ish uchun kerakligidan ko'proq qator o'qiladi va sahifa to'lmasa
oyna ikkilantiriladi. Bitta videoni minglab marta yuklagan
foydalanuvchida sahifa hech qachon to'lmaydi — oyna butun tarix
hajmigacha o'sardi, ya'ni tuzatilgan nuqsonning o'zi qaytib kelardi.
`_HISTORY_MAX_FETCH = 5 000` qo'yildi: chegaraga yetganda sahifa qisqa
chiqishi mumkin, bu xotirani portlatishdan yaxshiroq.

**`collect()` eski nusxa shaklida yiqilardi.** Panel raqamlari
`stats_snapshot` da JSON sifatida yotadi va `AdminOverview(**payload)`
bilan qayta quriladi. Relizda yangi ko'rsatkich qo'shilsa, taymer
nusxani yangilaguncha (kuniga bir marta) panel `TypeError` bilan
ochilmasdi. Endi nomuvofiq nusxa tashlanadi va raqamlar qaytadan
hisoblanadi.

Naqsh yana takrorlanmasligi uchun u CI'ga chiqarildi:
`tests/unit/test_no_unbounded_reads.py` `LIMIT`siz o'qigan har bir
funksiyani topadi va ularning har biri sababi bilan ro'yxatga olinishini
talab qiladi. Qoida yozilishi bilan **to'qqizta joyni** ko'rsatdi va
ulardan ikkitasi haqiqiy nuqson bo'lib chiqdi:

* `purge_old_receipts()` — muddati o'tgan P2P cheklarni ORM obyektlari
  sifatida o'qib, bittalab tozalardi. 10M foydalanuvchili bazada cheklar
  yuz minglab bo'lishi mumkin. Bo'laklab va bitta `UPDATE` bilan
  qayta yozildi.
* `expire_stale()` — muddati o'tgan obunalarni xuddi shunday o'qirdi.
  Bitta `UPDATE` ga aylantirildi.

Qolgan yettitasi haqiqatan xavfsiz (slotlar, kanallar, bitta
foydalanuvchi doirasidagi o'qishlar) va endi sababi bilan
hujjatlashtirilgan.

Bundan tashqari `audience()` ilova kodida umuman ishlatilmasligi
aniqlandi — u faqat testlarda qoldi. Olib tashlanmadi (auditoriya
tarkibini tekshiradigan testlar foydali), lekin docstring'iga
o'lchangan narxi yozildi.

Toza chiqqan yo'nalishlar: Redis'da `KEYS`/`SCAN` yo'q, `except: pass`
faqat `CancelledError` da, vaqtinchalik fayllar `TemporaryDirectory`
bilan, `asyncio.gather` chegarasiz ishlatilmaydi, `TelegramRetryAfter`
qayta urinish bilan ishlanadi, foydalanuvchi kiritgan qiymat fayl
nomiga tushmaydi.


## Ochiq bandlar

- **Segment soni** `platforma` filtri bilan 10.8 s. Broadcast boshlanishida
  bu bir marta bo'ladi va fonda ketadi, lekin admin segment tanlaganda ham
  ko'rsatiladi — u yerda kutish seziladi. Yechim `/stats` dagi kabi
  oldindan hisoblash bo'lardi, lekin segment kombinatsiyalari cheksiz.
- **To'liq broadcast oqimini miqyosda sinab bo'lmaydi:** 10M xabar 25 msg/s
  da 4.6 kun oladi. Oqimning o'zi kichik hajmda haqiqiy Telegram serveri
  bilan to'liq sinalgan (116 test), miqyosda esa qismlari alohida
  o'lchangan — auditoriya o'qish, yetkazish yozuvi, tezlik chegarasi.
- **Gorizontal miqyoslash** (bir necha bot nusxasi) ko'rilmagan. Bu
  arxitektura qarori: hozirgi bitta nusxa 710 oqim/s ko'taradi va
  Telegram chegarasi 30 msg/s — ya'ni ikkinchi nusxa hozircha foyda
  bermaydi.

## Sinov bazasini qayta qurish

```bash
sudo mysql -e "CREATE DATABASE tezsaver_scale CHARACTER SET utf8mb4;
               GRANT ALL ON tezsaver_scale.* TO 'tezsaver'@'localhost';"
DB_URL=...tezsaver_scale alembic upgrade head   # Alembic faqat DB_URL ni o'qiydi
python scripts/scale_seed.py 10000000 30000000 30000000   # ~19 daqiqa
python scripts/scale_bench.py
```

To'ldirish tezligi: `users` 113k qator/s, `downloads` 75k/s,
`media_cache` 46k/s (5 ustunli unique indeks sekinlashtiradi). MySQL
`INSERT … SELECT` ni bitta thread'da bajaradi — bo'laklarni parallel
yuborsa 4–8 barobar tez bo'lardi.

Sinov tugagach bazani tashlang: `DROP DATABASE tezsaver_scale` (15 GB).

## 1M dagi eski o'lchov (2026-09-09)

O'sha o'lchov bitta nuqsonni ochgan edi: `/reklama` menyusi **33.4
soniya** davom etardi va jarayonni 3 051 MB gacha o'stirardi —
`audience_count()` butun auditoriyani ORM obyektlari bilan yuklardi.
Sanash bazaga o'tkazildi, tarqatish kalit bo'yicha sahifalanadi.

|                     | Oldin                | Keyin             |
| ------------------- | -------------------- | ----------------- |
| `audience_count()`  | 33 400 ms, +2 855 MB | **257 ms, +1 MB** |
| `language_counts()` | 326 ms               | **134 ms**        |
