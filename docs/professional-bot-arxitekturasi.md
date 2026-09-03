# Professional Telegram botlar qanday qurilyapti — tadqiqot

> **Maqsad:** TezSaver_Bot ni havaskor darajadan ishlab chiqarish (production)
> darajasiga olib chiqish uchun dunyo amaliyotini o'rganish.
>
> **Sana:** 2026-yil sentyabr. **Metodologiya:** ochiq manbalar, rasmiy hujjatlar
> va amaliyotchilarning tajriba maqolalari bo'yicha internet qidiruvi.
>
> ⚠️ **Manbalar haqida ogohlantirish:** tadqiqot paytida `core.telegram.org` va
> `docs.aiogram.dev` tarmoq proksisi tomonidan bloklangan edi, shuning uchun
> quyidagi raqamlar ikkilamchi manbalardan olingan. **Kod yozishdan oldin har bir
> aniq sonni rasmiy hujjatdan qayta tasdiqlang** — Telegram cheklovlari tez-tez
> o'zgaradi.

---

## 1. Telegram platformasining qat'iy cheklovlari

Bu raqamlar sizning arxitekturangizni belgilaydi — ularni "keyinroq optimallashtiramiz"
deb qoldirib bo'lmaydi.

### 1.1. Xabar yuborish tezligi

| Cheklov | Qiymat |
| --- | --- |
| Umumiy broadcast | ~30 xabar/sekund |
| Bitta chatga | ~1 xabar/sekund (qisqa portlashlarga ruxsat) |
| Guruhga | ~20 xabar/daqiqa |
| Paid Broadcasts bilan | 1000 xabar/sekund gacha |

**Muhim:** [Paid Broadcasts](https://pipsync.io/en/blog/telegram-rate-limits) rejimi
30/sek dan ortiq har bir xabar uchun 0.1 Stars oladi va uni yoqish uchun botda kamida
**100 000 Stars balansi** hamda **100 000 oylik faol foydalanuvchi** bo'lishi kerak —
ya'ni bu erta bosqichdagi loyiha uchun yechim emas.

[Manbalarga ko'ra](https://pipsync.io/en/blog/telegram-rate-limits) Telegram 2025-yil
boshidan beri rate limit'larni **ikki marta qattiqlashtirgan**: 2024-yilda muammosiz
ishlagan botlar endi vaqti-vaqti bilan `429 Too Many Requests` oladi yoki xabarlari
sukut bilan kechiktiriladi.

**Amaliy xulosa:** bot kodida markazlashgan **rate limiter** bo'lishi shart. Har bir
`send_*` chaqiruvi shu qatlamdan o'tishi va `429` da `retry_after` ni hurmat qilishi kerak.

### 1.2. Fayl hajmi — bu media bot uchun eng muhim cheklov

| Rejim | Cheklov |
| --- | --- |
| Standart Bot API — yuklash (upload) | **50 MB** |
| Standart Bot API — olish (`getFile`) | 20 MB |
| **O'z serveringizdagi Bot API** | **~2000 MB (2 GB)** |
| `file_id` orqali qayta yuborish | **cheklov yo'q** |

[Telegram Bot API server'i ochiq kodli](https://github.com/tdlib/telegram-bot-api) va
uni o'z serveringizda ishga tushirsangiz, cheklov 2 GB gacha ko'tariladi.
[Tayyor Docker image'lar ham mavjud](https://dev.to/joybtw/how-i-self-hosted-the-telegram-bot-api-with-docker-to-bypass-50mb-upload-limits-483a).

> **Diqqat:** lokal server'ga o'tishdan oldin
> `https://api.telegram.org/bot<TOKEN>/logout` chaqirilishi **shart**, aks holda bot
> yangi serverda ishlamaydi.

### 1.3. `file_id` — media bot uchun eng katta optimizatsiya

Telegram serverida allaqachon turgan faylni qayta yuklash **shart emas**: bot yuborgan
har bir fayl javobida `file_id` qaytadi va uni saqlab qo'yib, keyingi safar shu
`file_id` ni yuborish kifoya.

[grammY hujjatlariga ko'ra](https://grammy.dev/guide/files) bu usulda **hajm cheklovi
umuman yo'q** va bu multipart yuklashdan ancha tez.

**Amaliy xulosa TezSaver uchun:** `(platforma, video_id, sifat)` → `file_id` jadvali
yarating. Bir xil YouTube videoni ikkinchi foydalanuvchi so'raganda:
- yt-dlp ishga tushmaydi,
- disk band bo'lmaydi,
- javob ~50 marta tezroq bo'ladi,
- 50 MB cheklovi ham aylanib o'tiladi (chunki fayl allaqachon Telegram'da).

Bu bitta optimizatsiya server xarajatining katta qismini tejaydi.
Ammo esda tuting: `file_id` **botga xos** (boshqa bot uni ishlata olmaydi) va
vaqt o'tishi bilan yaroqsiz bo'lishi mumkin — `BadRequest` da qayta yuklashga
tayyor bo'ling.

---

## 2. Arxitektura

### 2.1. Webhook va long polling

| | Long polling | Webhook |
| --- | --- | --- |
| Bir nechta instance | ❌ `409 Conflict` | ✅ load balancer ortida |
| Infratuzilma | oddiy | Nginx / Ingress, TLS kerak |
| Kim uchun | prototip, kichik bot | **ishlab chiqarish** |

Telegram bitta token uchun **bir vaqtning o'zida faqat bitta `getUpdates`** ga ruxsat
beradi — ikkita jarayon polling qilsa, biri `409 Conflict` oladi
([manba](https://gramio.dev/updates/webhook)). Ya'ni **long polling bilan gorizontal
kengaytirish mumkin emas**.

Webhook esa standart infratuzilma ortida ishlaydi: health check, deploy, observability —
barchasi odatiy veb-servis kabi
([manba](https://medium.com/@virtualik/stop-polling-telegram-every-second-production-ready-webhooks-with-fastapi-aiogram-and-docker-a0b240cd7ee4)).

**Tavsiya:** ishlab chiqishda polling, ishlab chiqarishda webhook. Ikkalasini bir xil
`Dispatcher` bilan ishlaydigan qilib yozing — bu aiogram 3 da tabiiy.

### 2.2. Qatlamli tuzilma

Dunyodagi jiddiy aiogram loyihalari deyarli bir xil tuzilmaga keladi
([namuna template](https://github.com/welel/aiogram-bot-template)):

```
app/
  bot/
    handlers/      # faqat Telegram bilan gaplashadi, biznes mantiq YO'Q
    middlewares/   # throttling, DB sessiya, i18n, foydalanuvchi konteksti
    keyboards/
    states/        # FSM holatlari
  services/        # biznes mantiq: yuklash, obuna, kvota
  repositories/    # DB bilan ishlash (SQLAlchemy shu yerda qamalgan)
  models/          # SQLAlchemy modellari
  config/
  main.py
```

**Asosiy qoida:** handler ichida SQL ham, `yt_dlp` ham bo'lmaydi. Handler faqat
xabarni oladi, servisni chaqiradi, javobni formatlaydi. Bu testlashni mumkin qiladi.

Kattaroq jamoalar bunga [Repository pattern va DI konteyner](https://deepwiki.com/Peopl3s/clean-architecture-fastapi-project-template/4.4-dependency-injection-with-dishka)
(masalan `dishka`) qo'shadi: repozitoriylar `Protocol` sifatida e'lon qilinadi,
konkret implementatsiya esa infratuzilma qatlamida qoladi — natijada servislarni
mock bilan sinash oson bo'ladi.

> **TezSaver uchun maslahat:** DI konteynerni **hozir qo'shmang**. Avval
> `handlers / services / repositories` ajratilsin; DI keyinchalik, murakkablik
> o'sganda kerak bo'ladi.

### 2.3. Uzoq davom etadigan ishlar — navbat (task queue)

Video yuklash 10–300 sekund davom etadi. Buni handler ichida qilish mumkin emas:
webhook'ga javob kechikadi, bitta sekin yuklash butun botni bloklaydi.

**Standart yechim:** handler navbatga vazifa qo'yadi va darhol "⏳ Yuklanmoqda…"
deb javob beradi; alohida **worker** jarayoni yuklab, foydalanuvchiga natijani
yuboradi.

| Vosita | Xususiyati |
| --- | --- |
| **Celery** | Eng mashhur, ekotizimi katta, lekin sinxron ildizli |
| **[Taskiq](https://github.com/taskiq-python/taskiq)** | To'liq async, aiogram/FastAPI bilan tabiiy mos |
| **arq** | Sodda, Redis asosida, async |
| **Dramatiq** | Soddaroq Celery alternativi |

[2026-yildagi taqqoslashga ko'ra](https://pyrastra.com/posts/python-task-queues-celery-dramatiq-taskiq-2026/)
async loyihalar uchun Taskiq yoki arq tabiiyroq tanlov.

**Tavsiya TezSaver uchun:** `arq` yoki `taskiq` (ikkalasi ham Redis bilan ishlaydi,
Redis esa FSM uchun ham kerak bo'ladi — ya'ni qo'shimcha infratuzilma emas).

### 2.4. FSM holati — `MemoryStorage` ishlab chiqarishda ishlamaydi

Bir nechta instance ishlaganda har birining o'z xotirasi bo'ladi va foydalanuvchi
navbatdagi xabari boshqa instance'ga tushib, holat yo'qoladi
([manba](https://medium.com/@strongnationdev/the-secrets-behind-building-telegram-bots-that-scale-to-thousands-of-users-737236156377)).

**Yechim:** `RedisStorage`. Bu bir instance'da ham foydali — bot qayta ishga
tushganda foydalanuvchilar dialog o'rtasida qolib ketmaydi.

### 2.5. Miqyoslash bosqichlari

Amaliyotchilarning tajribasiga ko'ra o'sish shunday kechadi:

| Foydalanuvchi | Nima qo'shiladi |
| --- | --- |
| ~1 000 | SQLite → PostgreSQL/MySQL |
| ~10 000 | Redis (kesh + FSM), navbat |
| ~100 000 | Webhook + bir nechta instance, ulanish havzalarini sozlash |
| 300 000+ | Ikki qavatli kesh (L1 xotira + L2 Redis), *stampede protection* |

[300k+ foydalanuvchiga yetgan bot tajribasi](https://divkix.me/blog/scaling-telegram-bot-300k-users/)
alohida o'qishga arziydi.

---

## 3. Ma'lumotlar bazasi (SQLAlchemy 2 async)

[Rasmiy va amaliy tavsiyalar](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html):

* **Bitta jarayonga bitta `engine`**, har bir ish birligiga (update'ga) alohida
  qisqa umrli `AsyncSession`.
* **Sessiyani hech qachon `await` chegaralari orqali baham ko'rmang** — parallel
  vazifalarning har birida o'z sessiyasi bo'lishi kerak.
* `expire_on_commit=False` — async'da kutilmagan qayta yuklashlarning oldini oladi.
* Xatolikda `rollback`, muvaffaqiyatda `commit`, har doim `close`.

**aiogram bilan bog'lash:** buni **middleware** orqali qiling — middleware har bir
update uchun sessiya ochib, uni handler'ga `data["session"]` sifatida uzatadi va
oxirida yopadi. Bu FastAPI'dagi `Depends` ning aiogram'dagi ekvivalenti.

```python
# Taxminiy namuna — app/bot/middlewares/database.py
class DatabaseMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        async with self._session_factory() as session:
            data["session"] = session
            return await handler(event, data)
```

---

## 4. Media quvuri (yt-dlp) — eng nozik qism

Bu bo'lim TezSaver uchun eng muhimi: **professional yuklovchi botlarning aksariyat
vaqti aynan shu yerda ketadi.**

### 4.1. yt-dlp doim buziladi — bu normal holat

[Amaliyotchilarga ko'ra](https://vidkraken.com/blog/how-to-update-yt-dlp) platformalar
tez-tez o'zgaradi, shuning uchun:

* **stable** kanal — taxminan oyiga bir marta chiqadi;
* **nightly** kanal — o'zgarish bo'lgan har kuni chiqadi, tuzatishlar bu yerga
  birinchi tushadi.

**Ishlab chiqarish uchun tavsiya:** versiyani **qadab qo'ying** (biz shunday
qilganmiz: `yt-dlp==2025.8.20`), lekin **haftada bir marta** yangi stable'ga
qayta qurish jarayonini o'rnating. Aks holda bot bir kun kelib sekin-asta
"hech narsa yuklanmaydi" holatiga tushadi.

> Buni CI'da avtomatlashtirish mumkin: haftalik job yangi yt-dlp bilan smoke test
> o'tkazib, muvaffaqiyatli bo'lsa PR ochadi.

### 4.2. Bot deb aniqlanish ("Sign in to confirm you're not a bot")

Bu **serverdan** yuklashda eng ko'p uchraydigan xato. Sabablari va yechimlari
([1](https://github.com/yt-dlp/yt-dlp/issues/12264),
[2](https://vidkraken.com/blog/yt-dlp-sign-in-to-confirm-not-a-bot),
[3](https://www.technetexperts.com/fix-yt-dlp-cloud-signin-error/)):

| Sabab | Yechim | Izoh |
| --- | --- | --- |
| Data-center IP obro'si past | Residential proxy, IP rotatsiyasi | Eng samarali, lekin pullik |
| Sessiya tekshiruvi | `--cookies` / `--cookies-from-browser` | Cookie'lar muddati tugaydi |
| Proof-of-origin (PO token) | **Client'ni almashtirish** (`player_client`) | Manbalarga ko'ra eng ishonchli va akkaunt talab qilmaydi |

> ⚠️ **Muhim ogohlantirish:** shaxsiy YouTube akkauntingiz cookie'larini serverga
> qo'ymang — akkaunt bloklanishi mumkin. Agar cookie ishlatilsa, alohida
> "qurbon" akkaunt ishlatiladi.

**Arxitekturaviy xulosa:** yuklash **har doim muvaffaqiyatsiz bo'lishi mumkin**
deb faraz qiling. Kerak bo'ladi:
* aniq xato turlarini ajratish (bot detection / geo-blok / o'chirilgan video /
  hajm chegarasi),
* foydalanuvchiga tushunarli xabar (stack trace emas),
* qayta urinish (retry) siyosati,
* xato statistikasi — qaysi platforma qanchalik tez-tez yiqilayotganini bilish uchun.

### 4.3. Instagram va TikTok uchun `curl_cffi` SHART

Bu bizning loyihamizga to'g'ridan-to'g'ri tegishli topilma:

[yt-dlp Instagram ekstraktori brauzer impersonatsiyasini talab qiladi](https://github.com/JunkFood02/Seal/issues/2566),
va `curl_cffi` bo'lmasa quyidagi xato chiqadi:

```
The extractor is attempting impersonation, but no impersonate target is available
```

[TikTok uchun ham xuddi shunday](https://github.com/yt-dlp/yt-dlp/issues/15505).

**Yechim:** `pip install "yt-dlp[default,curl-cffi]"` — ya'ni `requirements.txt` da
`yt-dlp` emas, `yt-dlp[curl-cffi]` bo'lishi kerak.

#### Bizning loyihamizda tekshirilgan (2026-09-03)

Bu faqat internetdagi da'vo emas — hozirgi muhitimizda o'lchab ko'rildi:

```console
$ python -c "from importlib.metadata import metadata; print(metadata('yt-dlp').get_all('Provides-Extra'))"
['build', 'curl-cffi', 'default', 'dev', 'pyinstaller', 'secretstorage', 'static-analysis', 'test']

$ python -c "import curl_cffi"
ModuleNotFoundError: No module named 'curl_cffi'

$ python -c "from yt_dlp import YoutubeDL; \
    print(len(list(YoutubeDL({'quiet': True})._get_available_impersonate_targets())))"
0
```

* `curl-cffi` extra'si `yt-dlp==2025.8.20` da **mavjud** — ya'ni tuzatish bir qatorlik.
* Ammo hozir o'rnatilmagan va **impersonate target'lar soni = 0**.
* Demak, bugungi holatda Instagram va TikTok yuklashlari **ishlamaydi**.

Tuzatish: `requirements.txt` da `yt-dlp==2025.8.20` → `yt-dlp[curl-cffi]==2025.8.20`.

### 4.4. FFmpeg

`FFmpegVideoRemuxer`, audio ajratish, thumbnail olish — barchasi FFmpeg'ga bog'liq.
Docker image'ga `ffmpeg` ni **albatta** qo'shing va `FFMPEG_BINARY_PATH` orqali
aniq yo'lni bering (PATH'ga tayanmang).

---

## 5. Pul: **Telegram Stars majburiy** ⚠️

Bu tadqiqotdagi eng muhim topilma va u loyihamizning hozirgi rejasiga to'g'ridan-to'g'ri
zid keladi.

[Telegram rasmiy siyosatiga ko'ra](https://core.telegram.org/bots/payments-stars):

> **Raqamli tovar va xizmatlar uchun to'lovlar faqat Telegram Stars orqali amalga
> oshirilishi kerak. Uchinchi tomon to'lov provayderlari orqali raqamli tovarlarni
> sotib bo'lmaydi.**

Sababi: App Store va Play Store'ning ilova ichidagi xaridlar bo'yicha qoidalari.
Agar bot raqamli xizmatni boshqa valyuta yoki tashqi provayder orqali sotsa,
**Telegram uni mobil foydalanuvchilarga ko'rsatmaydi**
([manba](https://www.mava.app/blog/a-guide-to-accepting-payments-in-telegram)).

### Bu bizga nimani anglatadi

Hozirgi `settings.py` da:

```python
CLICK_SECRET_KEY: Optional[SecretStr]   # ⚠️ raqamli xizmat uchun ishlatilmaydi
PAYME_SECRET_KEY: Optional[SecretStr]   # ⚠️
PRO_ACCOUNT_PRICE: float = 2.99         # USD — Stars'da bo'lishi kerak
```

PRO obuna — **raqamli xizmat**. Uni Click/Payme orqali bot ichida sotish Telegram
qoidalariga zid va bot mobil foydalanuvchilarga ko'rinmay qolishi mumkin.

**Variantlar:**

1. **PRO obunani Telegram Stars'ga o'tkazish** (tavsiya etiladi) — `XTR` valyutasi,
   `sendInvoice`, obunani qo'llab-quvvatlaydi.
2. Click/Payme'ni faqat **jismoniy tovar yoki bot tashqarisidagi xizmat** uchun
   qoldirish (bizning holatda bunday narsa yo'q).
3. To'lovni butunlay bot tashqarisidagi veb-saytga chiqarish — bu ham xavfli
   hudud, qoidalarni diqqat bilan o'qish kerak.

> Bu **huquqiy/siyosat masalasi**, texnik emas — qaror qabul qilishdan oldin
> [Telegram Bot Developer ToS](https://telegram.org/tos/bot-developers) va
> [Stars ToS](https://telegram.org/tos/stars) ni to'liq o'qib chiqing.

---

## 6. Ishonchlilik va kuzatuv (observability)

Professional botni "ishlayaptimi?" degan savolga **grafik bilan** javob bera olish
kerak. Minimal to'plam:

| Qatlam | Vosita | Nima beradi |
| --- | --- | --- |
| Xatolar | **Sentry** | Xatolarni guruhlash, stack trace, release bo'yicha kuzatish |
| Metrikalar | **Prometheus + Grafana** | Yuklashlar soni, davomiyligi, xato foizi, navbat uzunligi |
| Loglar | Strukturalangan JSON loglar | Qidirish va filtrlash |
| Alert | Telegram/PagerDuty | Xato foizi oshganda xabar |

[Sentry](https://martinuke0.github.io/posts/2026-06-02-mastering-sentry-implementing-modern-error-monitoring-and-observability-for-production-ready-applications/)
real vaqtda xatolarni birlashtiradi va Prometheus/Grafana bilan birga ishlaydi.
Faqat "Telegram'ga alert yuborish" yetarli emas — dashboard, guruhlash va tracing
bo'lmaydi.

**Kuzatish shart bo'lgan biznes-metrikalar (TezSaver uchun):**
* yuklash muvaffaqiyat foizi — **platforma bo'yicha ajratilgan** (YouTube alohida,
  Instagram alohida) — bu ekstraktor buzilganini birinchi bo'lib ko'rsatadi;
* `file_id` kesh hit-rate — tejamkorlik ko'rsatkichi;
* p50/p95 yuklash davomiyligi;
* navbat uzunligi va kutish vaqti;
* `429` xatolar soni.

### Graceful shutdown

Deploy paytida bot yarim yuklangan videoni tashlab ketmasligi kerak. Standart naqsh
([manba](https://oneuptime.com/blog/post/2026-01-16-docker-graceful-shutdown-signals/view)):

1. `SIGTERM` keladi;
2. bot yangi update qabul qilishni to'xtatadi (readiness → 503);
3. joriy vazifalar tugatiladi (`stop_grace_period` / `terminationGracePeriodSeconds`);
4. DB va Redis ulanishlari yopiladi.

Kubernetes'da `liveness` doim 200 qaytarishi, `readiness` esa to'xtash boshlanganda
503 qaytarishi kerak — aks holda o'chish paytida keraksiz qayta ishga tushirishlar
zanjiri boshlanadi.

---

## 7. Suiiste'molga qarshi himoya (throttling)

Media bot uchun bu ixtiyoriy emas: bitta foydalanuvchi 100 ta havola tashlasa,
serveringiz yotadi.

aiogram 3 da rasmiy `ThrottlingMiddleware` **yo'q** — jamoa yechimlaridan
foydalaniladi ([issue #1413](https://github.com/aiogram/aiogram/issues/1413),
[aiogram-tool](https://pypi.org/project/aiogram-tool/1.2.2/)).

**Kerakli qatlamlar:**

| Daraja | Maqsad |
| --- | --- |
| Xabar chastotasi | Sekundiga N ta update (Redis'da hisoblagich) |
| Bir vaqtdagi yuklashlar | Foydalanuvchiga 1, PRO'ga 3 (semafor) |
| Kunlik kvota | Bepul: N ta video/kun; PRO: cheksiz |
| Umumiy yuk | Global semafor — server imkoniyatidan oshmaslik |

Redis'da saqlash muhim: bot qayta ishga tushganda yoki bir nechta instance bo'lganda
cheklovlar saqlanib qoladi.

---

## 8. Ko'p tillilik (i18n)

O'zbek bozori uchun bu deyarli majburiy: **uz / ru / en**.

aiogram'da tayyor yechim bor — [`aiogram.utils.i18n`](https://docs.aiogram.dev/en/latest/utils/i18n.html),
GNU gettext va Babel asosida. Muqobil: [`aiogram-i18n`](https://aiogram-i18n.readthedocs.io/)
(Fluent formatini ham qo'llab-quvvatlaydi).

Ish tartibi: `pybabel extract` → `pybabel init` → tarjima → `pybabel compile`.

**Muhim:** matnlarni **birinchi kundan** `_()` ichiga oling. Keyinchalik 200 ta
handler'dan matn yig'ish og'riqli bo'ladi.

---

## 9. Testlash

Handler'larni haqiqiy Telegram'siz sinash mumkin:

* [`aiogram`ning o'z `MockedBot`i](https://github.com/aiogram/aiogram/blob/dev-3.x/tests/mocked_bot.py) —
  so'rovlarni `deque`ga yig'adi, javoblarni oldindan tayyorlash mumkin;
* [`aiogram_tests`](https://github.com/OCCASS/aiogram_tests) — handler'ni to'g'ridan-to'g'ri
  sinash uchun;
* `aiogram-test-framework` — middleware zanjiri bilan birga to'liq simulyatsiya.

**Test piramidasi TezSaver uchun:**

| Daraja | Nimani sinaydi | Tashqi bog'liqlik |
| --- | --- | --- |
| Unit | Servislar, kvota mantiq, URL parser | Yo'q |
| Integration | Repozitoriylar | Test DB (yoki SQLite) |
| Handler | Javob matni, klaviatura, FSM o'tishlari | `MockedBot` |
| Smoke | Haqiqiy yt-dlp bilan 1-2 ta havola | Tarmoq (CI'da nightly) |

`yt_dlp` ni unit testlarda **hech qachon** haqiqiy chaqirmang — mock qiling.
Haqiqiy yuklashni alohida, kunlik smoke test'ga chiqaring.

---

## 10. Huquqiy jihatlar ⚖️

> Bu bo'lim yuridik maslahat emas — faqat ochiq manbalardagi ma'lumot. Jiddiy
> qaror qabul qilishdan oldin yurist bilan maslahatlashing.

Yuklovchi botlar huquqiy jihatdan **xavfli hududda** ishlaydi:

* YouTube ToS kontentni yuklab olishni **aniq taqiqlaydi** (YouTube o'zi yuklash
  tugmasi bergan yoki alohida litsenziya bo'lgan holatlardan tashqari)
  ([manba](https://legallyexplained.com/is-it-legal-to-download-youtube-videos/)).
* **2026-yil fevral:** AQSh sudi YouTube'ning "rolling cipher" mexanizmini
  DMCA §1201 ma'nosidagi **himoya vositasi** deb tan oldi va uni aylanib o'tish
  fuqarolik javobgarligini keltirib chiqarishi mumkinligini hukm qildi
  ([manba](https://www.medianama.com/2026/02/223-dmca-ruling-third-party-youtube-downloads-legal-risks-creators/)).
* Tijorat maqsadida (obuna sotib) ishlatilganda xavf **sezilarli darajada
  yuqoriroq** — huquq egalari kommersiya miqyosidagi foydalanishni faol kuzatadi.

**Xavfni kamaytirish choralari (amaliyotda ko'p qo'llaniladi):**

1. Foydalanish shartlari (ToS) va javobgarlikni rad etish (disclaimer) — mas'uliyat
   foydalanuvchida ekanini aniq yozish;
2. DMCA shikoyatlari uchun aloqa kanali va o'chirish tartibi;
3. Yuklangan faylni serverda uzoq saqlamaslik (faqat vaqtinchalik);
4. Mualliflik huquqi bilan himoyalangan kontentni ommaviy qayta tarqatmaslik;
5. Yurisdiktsiyani hisobga olish — O'zbekiston qonunchiligi va bot ishlayotgan
   server joylashgan davlat qonunchiligi.

---

## 11. TezSaver uchun aniq bo'shliqlar ro'yxati

Tadqiqot natijalarini loyihamizning **hozirgi holatiga** solishtirish:

| # | Bo'shliq | Ta'sir | Muhimlik |
| --- | --- | --- | --- |
| 1 | **PRO obuna Click/Payme orqali** — Telegram raqamli tovarlar uchun Stars'ni majburiy qilgan | Bot mobil foydalanuvchilarga ko'rinmay qolishi mumkin | 🔴 Kritik |
| 2 | **`yt-dlp` da `curl-cffi` extra yo'q** | Instagram va TikTok umuman ishlamaydi | 🔴 Kritik |
| 3 | **`file_id` keshi yo'q** | Har safar qaytadan yuklash — server va vaqt isrofi | 🔴 Yuqori |
| 4 | **50 MB cheklovi hisobga olinmagan** (`MAX_FILE_SIZE_MB=50`) | Katta videolar yuborilmaydi; lokal Bot API server kerak | 🟠 Yuqori |
| 5 | **Navbat (task queue) yo'q** | Uzoq yuklash butun botni bloklaydi | 🟠 Yuqori |
| 6 | **Throttling yo'q** | Bitta foydalanuvchi serverni yotqiza oladi | 🟠 Yuqori |
| 7 | **FSM storage tanlanmagan** | Ko'p instance'da holat yo'qoladi | 🟡 O'rta |
| 8 | **Rate limiter yo'q** (`429` bilan ishlash) | Xabarlar yo'qoladi | 🟡 O'rta |
| 9 | **Sentry / metrikalar yo'q** | Ekstraktor buzilganini foydalanuvchidan bilib olasiz | 🟡 O'rta |
| 10 | **i18n yo'q** | Keyinchalik qo'shish qimmat | 🟡 O'rta |
| 11 | **yt-dlp yangilash jarayoni yo'q** | Bot asta-sekin ishlamay qoladi | 🟡 O'rta |
| 12 | **Docker / deploy yo'q** | Takrorlanadigan muhit yo'q | 🟢 Past |
| 13 | **ToS / DMCA siyosati yo'q** | Huquqiy xavf | 🟢 Past (lekin ishga tushirishdan oldin shart) |

### Tavsiya etilgan tartib

**1-bosqich — poydevor (bot ishlaydigan holatga keltirish)**
1. `handlers / services / repositories` qatlamlarini ajratish
2. DB modellari + Alembic migratsiyalari
3. `requirements.txt` da `yt-dlp[curl-cffi]` ga o'tish *(2-bo'shliq)*
4. Bitta platformadan (YouTube) yuklash uchdan-uchgacha ishlashi
5. Redis: FSM storage *(7-bo'shliq)*

**2-bosqich — barqarorlik**
6. Navbat (arq/taskiq) + worker *(5-bo'shliq)*
7. Throttling va kvota middleware *(6-bo'shliq)*
8. `file_id` keshi *(3-bo'shliq)* ← **eng katta samara beradigan optimizatsiya**
9. Rate limiter va `429` bilan to'g'ri ishlash *(8-bo'shliq)*
10. Xatolarni tasniflash va foydalanuvchiga tushunarli xabarlar

**3-bosqich — professional daraja**
11. Webhook rejimi + Docker + graceful shutdown
12. Sentry + Prometheus metrikalari *(9-bo'shliq)*
13. i18n (uz/ru/en) *(10-bo'shliq)*
14. Lokal Bot API server — 2 GB gacha fayllar *(4-bo'shliq)*
15. To'lov modelini Stars'ga o'tkazish *(1-bo'shliq)*
16. Haftalik yt-dlp yangilash avtomatikasi *(11-bo'shliq)*

---

## 12. Manbalar

**Telegram platformasi**
- [Telegram Bot Rate Limits in 2026 — pipsync.io](https://pipsync.io/en/blog/telegram-rate-limits)
- [Scaling Up IV: Flood Limits — grammY](https://grammy.dev/advanced/flood)
- [File Handling / file_id — grammY](https://grammy.dev/guide/files)
- [Bot Payments API for Digital Goods and Services — core.telegram.org](https://core.telegram.org/bots/payments-stars)
- [Telegram Bot Platform Developer ToS](https://telegram.org/tos/bot-developers)
- [Terms of Service for Telegram Stars](https://telegram.org/tos/stars)
- [Accepting Payments in Telegram: Complete Guide — mava.app](https://www.mava.app/blog/a-guide-to-accepting-payments-in-telegram)
- [telegram-bot-api (lokal server, ochiq kod)](https://github.com/tdlib/telegram-bot-api)
- [Self-hosting Telegram Bot API with Docker](https://dev.to/joybtw/how-i-self-hosted-the-telegram-bot-api-with-docker-to-bypass-50mb-upload-limits-483a)

**Arxitektura va aiogram**
- [Long Polling vs Webhook — gramio.dev](https://gramio.dev/updates/webhook)
- [Production-Ready Webhooks with FastAPI, Aiogram and Docker](https://medium.com/@virtualik/stop-polling-telegram-every-second-production-ready-webhooks-with-fastapi-aiogram-and-docker-a0b240cd7ee4)
- [aiogram-bot-template — welel](https://github.com/welel/aiogram-bot-template)
- [Dependency Injection with Dishka](https://deepwiki.com/Peopl3s/clean-architecture-fastapi-project-template/4.4-dependency-injection-with-dishka)
- [aiogram ThrottlingMiddleware — issue #1413](https://github.com/aiogram/aiogram/issues/1413)
- [aiogram-tool (rate limiter, Redis)](https://pypi.org/project/aiogram-tool/1.2.2/)
- [Translation (i18n) — aiogram docs](https://docs.aiogram.dev/en/latest/utils/i18n.html)
- [aiogram-i18n](https://aiogram-i18n.readthedocs.io/)

**Miqyoslash**
- [How I Scaled a Telegram Bot to 300k+ Users](https://divkix.me/blog/scaling-telegram-bot-300k-users/)
- [The Secrets Behind Building Telegram Bots That Scale](https://medium.com/@strongnationdev/the-secrets-behind-building-telegram-bots-that-scale-to-thousands-of-users-737236156377)
- [Python Task Queues in 2026: Celery vs Dramatiq vs Taskiq](https://pyrastra.com/posts/python-task-queues-celery-dramatiq-taskiq-2026/)
- [Taskiq](https://github.com/taskiq-python/taskiq)

**Ma'lumotlar bazasi**
- [Asynchronous I/O (asyncio) — SQLAlchemy 2.0](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [Async SQLAlchemy, Without the Mess](https://medium.com/@Nexumo_/async-sqlalchemy-without-the-mess-b7bedc92e95d)

**yt-dlp**
- [yt-dlp (rasmiy repozitoriy)](https://github.com/yt-dlp/yt-dlp/)
- [How to Update yt-dlp (and Why You Have To Often)](https://vidkraken.com/blog/how-to-update-yt-dlp)
- [yt-dlp: "Sign in to confirm you're not a bot" — sabablari](https://vidkraken.com/blog/yt-dlp-sign-in-to-confirm-not-a-bot)
- [Sign in to confirm — yt-dlp issue #12264](https://github.com/yt-dlp/yt-dlp/issues/12264)
- [Fix yt_dlp "Sign in" Error on Cloud Hosts](https://www.technetexperts.com/fix-yt-dlp-cloud-signin-error/)
- [Instagram extraction requires impersonation (curl_cffi)](https://github.com/JunkFood02/Seal/issues/2566)
- [TikTok impersonation issue #15505](https://github.com/yt-dlp/yt-dlp/issues/15505)

**Ishonchlilik va kuzatuv**
- [Mastering Sentry: Modern Error Monitoring and Observability](https://martinuke0.github.io/posts/2026-06-02-mastering-sentry-implementing-modern-error-monitoring-and-observability-for-production-ready-applications/)
- [Docker Graceful Shutdown and Signal Handling](https://oneuptime.com/blog/post/2026-01-16-docker-graceful-shutdown-signals/view)
- [Configure Health Probes and Graceful Shutdown in Kubernetes](https://labs.iximiuz.com/challenges/configure-health-probes-and-graceful-shutdown-kubernetes-deployment-90e57daa)

**Testlash**
- [aiogram MockedBot](https://github.com/aiogram/aiogram/blob/dev-3.x/tests/mocked_bot.py)
- [aiogram_tests — OCCASS](https://github.com/OCCASS/aiogram_tests)

**Huquqiy**
- [DMCA ruling: third-party YouTube downloads legal risks (2026-02)](https://www.medianama.com/2026/02/223-dmca-ruling-third-party-youtube-downloads-legal-risks-creators/)
- [Is It Legal to Download YouTube Videos? 2026 Guide](https://legallyexplained.com/is-it-legal-to-download-youtube-videos/)
- [Is yt-dlp Legal? What You Need to Know](https://audioutils.com/blog/is-yt-dlp-legal)
