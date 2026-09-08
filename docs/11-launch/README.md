# 11 — Reliz materiallari

Homiyga slot sotish uchun alohida hujjat: [`homiy-taklifi.md`](homiy-taklifi.md).

Bu yerdagi matnlar **o'lchangan** faktlarga tayanadi:
`docs/research/botlar-inventarizatsiya.md` (17 ta raqobatchi bot sinaldi) va
`docs/07-adr/README.md` (qabul qilingan qarorlar).

---

## Nimani da'vo qila olamiz — va nimani yo'q

Bu jadval matn yozishdan oldin o'qiladi. Da'vo qilib bo'lmaydigan narsani
e'lon postiga yozish — birinchi kundan ishonchni yo'qotish.

| ✅ Rost, da'vo qilsa bo'ladi                       | Manba                                               |
| -------------------------------------------------- | --------------------------------------------------- |
| Yuklashlar tarixi va qayta yuklash                 | P2 #25 — sinalgan 17 botning **birortasida yo'q**   |
| Instagram karuseli to'liq keladi                   | P2 #28 — boshqalari faqat birinchisini oladi        |
| Sifat eslab qolinadi                               | P2 #29 — boshqalarida har safar qaytadan so'raladi  |
| O'zbek tili birinchi o'ringa                       | P2 #30 — ko'pchiligi rus/kirill aralash             |
| 2 GB gacha fayl                                    | Lokal Bot API (ADR-004); ko'pchilikda 50 MB chegara |
| Sifatni **hajmi bilan**, yuklashdan oldin tanlash  | Ilovada bor                                         |
| Bir marta yuklangan fayl darhol keladi             | `media_cache`, `file_id` bo'yicha                   |
| Guruhda `/dl` bilan ishlaydi                       | Ilovada bor                                         |
| Havola gap ichida yoki forward postda ham topiladi | Ilovada bor                                         |

| ❌ Da'vo qilib BO'LMAYDI | Sabab                                                                                                                  |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| "Reklamasiz"             | **ADR-014: cheklov yo'q.** `ads.enabled = True`, kuniga 3, haftasiga 7. Reklamasizlik — PRO ning qiymati, botning emas |
| "Obunasiz, shartsiz"     | Homiy gate bepul tarifda bor (ADR-002)                                                                                 |
| "Cheksiz"                | Bepulda kunlik limit bor (ADR-018); cheksizlik — PRO da                                                                |
| "TikTok ishlaydi"        | O'zbekistonda tarmoq darajasida bloklangan, ro'yxatdan chiqarilgan                                                     |
| "Har doim ishlaydi"      | Manba platformalar o'zgarsa buziladi (ADR-006: fallback yo'q)                                                          |

---

## Pozitsiyalash — bir gapda

> Yuklovchi botlar ko'p; ularning hech biri **siz oldin nima yuklaganingizni
> eslamaydi**. TezSaver eslaydi.

Ikkinchi darajali farq: o'zbek tili birinchi, karusel to'liq, sifat bir marta
tanlanadi.

---

## E'lon posti — o'zbekcha

> **TezSaver — yuklab beradi, va eslab qoladi**
>
> Havolani tashlaysiz — video yoki musiqa qaytadi. Oddiy.
> Farqi shundaki, u **oldin yuklaganlaringizni eslaydi**: bir marta olingan
> fayl keyingi safar darhol keladi, qidirib o'tirmaysiz.
>
> • Sifatni **hajmini ko'rib** tanlaysiz — 360p dan 1080p gacha yoki faqat audio
> • Instagram karuseli **to'liq** keladi — barcha rasm va videolar
> • 2 GB gacha fayl
> • Tanlagan sifatingiz eslab qolinadi — har safar qaytadan so'ralmaydi
> • Guruhda ham ishlaydi: `/dl havola`
> • Interfeys o'zbekcha (ruscha va inglizcha ham bor)
>
> YouTube · Instagram · Facebook · X · VK · Pinterest
>
> Bepul foydalanish uchun homiy kanallarga obuna bo'lish va kunlik limit bor.
> **PRO** — limitsiz, gate va reklamasiz.
>
> 👉 @TezSaver_Bot

## E'lon posti — ruscha

> **TezSaver — скачивает и запоминает**
>
> Отправляете ссылку — получаете видео или музыку. Просто.
> Разница в том, что бот **помнит, что вы уже скачивали**: однажды
> загруженный файл в следующий раз приходит мгновенно.
>
> • Качество выбираете, **видя размер файла** — от 360p до 1080p или только звук
> • Карусель Instagram приходит **целиком** — все фото и видео
> • Файлы до 2 ГБ
> • Выбранное качество запоминается — не спрашивает каждый раз
> • Работает в группах: `/dl ссылка`
> • Интерфейс на узбекском, русском и английском
>
> YouTube · Instagram · Facebook · X · VK · Pinterest
>
> Бесплатно — с подпиской на каналы спонсоров и дневным лимитом.
> **PRO** — без лимитов, без гейта и рекламы.
>
> 👉 @TezSaver_Bot

---

## Qisqa variantlar

**Bir qator (forward uchun):**

> Yuklovchi bot, lekin oldin yuklaganlaringizni eslaydi — @TezSaver_Bot

**Kanal bio / tavsif:**

> Video va musiqa yuklovchi. Sifatni hajmi bilan tanlaysiz, tarix saqlanadi,
> Instagram karuseli to'liq keladi. 2 GB gacha.

---

## Reliz oldidan tekshiriladigan ro'yxat

- [ ] `APP_ENV=production` (`.env`) — hozir `development`
- [ ] Homiy kanallar sozlangan (hozir 0 ta homiy, gate bo'sh ishlaydi)
- [ ] PRO narxi tasdiqlangan (`payments.*`)
- [x] Foydalanish shartlari nashr etilgan va botga ulangan (2026-09-08:
      telegra.ph + `/help`; BotFather'da bu maydon yo'q, faqat maxfiylik
      siyosati uchun bor)
- [ ] Serverga ko'chish — ADR-010 triggeri: **birinchi homiy to'lovi**
- [ ] Zaxira boshqa xostga chiqariladi (hozir o'sha diskda)
