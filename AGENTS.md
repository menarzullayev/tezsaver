# TezSaver_Bot — loyiha yo'riqnomasi (AGENTS.md)

Bu fayl barcha AI agentlar va odamlar uchun asosiy hujjat. `CLAUDE.md` unga ulanadi.

Telegram bot: YouTube, Instagram, TikTok, VK, X, Facebook va Pinterest'dan
video/audio yuklab beradi. Daromad modeli — homiy kanal slotlarini sotish
(ADR-002) va PRO obuna.

Stek: **Python 3.14**, aiogram 3, SQLAlchemy 2 (async) + MySQL, Redis + arq,
yt-dlp[curl-cffi] + FFmpeg, pydantic-settings, structlog, Fluent (fluent.runtime).

## Eng muhim tamoyil: sozlamalar kodda emas

`.env` da **faqat** bazaga va Redis'ga yetib borish uchun kerak bo'lgan 17 ta
qiymat bor. Qolgan **91 ta** tunable qiymat `app/modules/settings/domain/registry.py` da
e'lon qilinadi, `settings` jadvalida saqlanadi va admin panel orqali ish
vaqtida o'zgartiriladi — botni qayta ishga tushirmasdan.

```python
# ✅ To'g'ri
limit = await settings.get_int("limits.free_daily_downloads")

# ❌ Noto'g'ri — qiymat kodda qattiq yozilgan
limit = 10
```

**Sozlamani faqat admin panel orqali o'zgartiring.** Qiymatlar jarayon
ichida keshlanadi va kesh o'sha jarayonning o'z yozuvida yangilanadi.
Bazaga to'g'ridan-to'g'ri (yoki boshqa jarayondan) yozilgan qiymatni bot
qayta ishga tushmaguncha ko'rmaydi — 2026-09-09 da shu chalg'itdi.
`service.use_worker` yoqilsa worker ham alohida jarayon: unga ham shu
tegishli.

**Yangi tunable qo'shganda:** `registry.py` ga `SettingSpec` qo'shing va
tamom. Migratsiya kerak emas (jadvalda faqat o'zgartirilganlar saqlanadi),
admin panelga tegish kerak emas (u reyestrdan quriladi).

**Lekin uni haqiqatan o'qishni ham yozing.** 2026-09-09 da tekshirildi:
77 sozlamadan oltitasi hech qayerdan o'qilmasdi — admin ularni panelda
o'zgartira olardi va hech narsa bo'lmasdi.
`tests/unit/test_registry_is_wired.py` endi buni CI'da tutadi.

`.env` ga yangi maydon qo'shsangiz — `.env.example` ga ham qo'shing,
`tests/unit/test_bootstrap_settings.py::TestEnvExample` buni tekshiradi.

## Yangi til qo'shish

Matn `app/shared/i18n/locales/<til>/bot.ftl` (Fluent) ga qo'shiladi — **to'rtala
tilda** (`uz`, `ru`, `en`, `tg`) bir xil kalit. Til kodlari ro'yxati
(`LANGUAGES`, `app/shared/i18n/catalog.py`), til tanlash menyusi va testlar
shu fayllardan quriladi.

```python
"tg": {
    "lang.name": "🇹🇯 Тоҷикӣ",   # tugmadagi yagona matn — takrorlanmasin
    ...                          # qolgan 239 kalit
},
```

`pytest -q` shu zahoti yangi tilni ham tekshiradi: kalitlar to'liqmi,
`{parametr}` lar mos keladimi, `profile.description` Telegram chegarasiga
sig'adimi, xato matnlarining o'rin egallovchilari ma'lummi.

Bayroq uchun `custom_emoji_id` qidirish shart emas: `FlagsEmoji` packining
barcha 248 bayrog'i seed'da. Agar biror bayroq topilmasa test yiqiladi —
u holda `lang.name` dan bayroqni butunlay olib tashlang, aks holda o'sha
tugma qo'shnilaridan boshqacha ko'rinadi.

Til tanlash menyusi 12 tadan sahifalanadi; klient tili ro'yxatning
boshiga chiqadi (tanlov emas, tartib — `_order_languages`).

## Loyihaning holati

| Tayyor                                                             | Hali yo'q                                     |
| ------------------------------------------------------------------ | --------------------------------------------- |
| Dinamik sozlamalar — 91 ta; panelda bir bosishli tumbler va stepper | Tashqi to'lov sahifasi (Click/Payme callback) |
| 16 ta ORM jadvali + Alembic migratsiyalari                         | Mini App (v2 rejasida)                        |
| `file_id` keshi, limitlar, homiy gate                              | Mijoz self-service kabineti (v2)              |
| Havola tahlili (7 platforma), yt-dlp                               |                                               |
| Kesish: havola yoniga `1:30-2:00` yoziladi                         |                                               |
| Instagram: rasm va karusel (20 gacha) — asl o'lchamda              |                                               |
| Lokal Bot API serveri — 2000 MB (o'lchandi: 206 MB)                |                                               |
| Stars evaziga sotish (`sendPaidMedia`, 3 kirish nuqtasi)           |                                               |
| Join-request gate, chiqish kuzatuvi, bloklash kuzatuvi             |                                               |
| Admin biznes paneli: daromad, auditoriya, konversiya               |                                               |
| Tarixdan qayta yuklash (egalik tekshiruvi bilan)                   |                                               |
| Sifat tanlash: hajm bilan, yuklashdan oldin                        |                                               |
| Sifat kichik tomon bo'yicha; H.264+AAC kafolati (iPhone)           |                                               |
| Playlist chegarasi manbadayoq (`downloader.playlist_max_items`)    |                                               |
| Subtitr — alohida `.srt` hujjat (`downloader.subtitles`)           |                                               |
| To'lovlar: Stars obunasi (takrorlanuvchi) + P2P chek + qaytarish   |                                               |
| Homiy boshqaruvi: kanal, slot ijarasi, hisobot                     |                                               |
| Reklama broadcast (tezlik chegarasi bilan)                         |                                               |
| arq worker (`service.use_worker` bilan yoqiladi)                   |                                               |
| Handler'lar: start/til/yuklash/gate/sozlama/tarix/PRO/admin; guruhda avtomatik        |                                               |
| i18n: uz/ru/en/tg (256 kalit), buyruq menyusi, bot profili         |                                               |
| Maxfiylik siyosati va foydalanish shartlari — `/help` da           |                                               |
| Kunlik baza zaxirasi (butunlik tekshiruvi bilan)                   |                                               |
| Kunlik tozalash: chek, kesh, yetkazish, vaqtinchalik fayl                   |                                               |
| Panel raqamlari oldindan hisoblanadi (`stats_snapshot`)            |                                               |
| Kampaniya sweep taymeri (rejalashtirilgan, takroriy, API, trigger) |                                               |
| Sog'liq taymeri: Telegram/MySQL/Redis/disk, har 10 daqiqa          |                                               |
| 16 toifadagi 1571 test (qamrov 85.71%)                             |                                               |

**Mavjud bo'lmagan modullarni mavjud deb hisoblamang.**

Yuqoridagi raqamlar eskiradi. Ishonishdan oldin qayta sanang:

```bash
python -c "from app.modules.settings.domain.registry import REGISTRY; print(len(REGISTRY))"   # sozlamalar
python -c "from app.i18n.catalog import CATALOG; print(len(CATALOG['uz']))"  # i18n kalitlari
pytest -q --collect-only | tail -1                                           # testlar
```

## Rejalashtirish uchun manbalar

- [`docs/`](docs/) — 11 bosqichli hujjatlar (`01-vision` … `11-launch`)
- [`docs/07-adr/`](docs/07-adr/) — **22 ta qaror**, ularning beshtasida qayd
  etilgan risk bor. Yangi qatlam yozishdan oldin o'qing.
- [`docs/10-operations/miqyos.md`](docs/10-operations/miqyos.md) — **10M
  foydalanuvchi va 30M yuklashda** o'lchangan raqamlar, topilgan
  cheklovlar va ochiq bandlar. Yangi og'ir so'rov yozishdan oldin o'qing:
  u yerda `EXISTS` nega yordam bermagani va indeks qachon zarar
  keltirgani yozilgan.
- [`docs/08-technical-spec/bot-api-imkoniyatlari.md`](docs/08-technical-spec/bot-api-imkoniyatlari.md)
  — Bot API tarixi (2015–2026), loyihada nima ishlatilgani va
  ishlatilmagani. **Bot API haqidagi har qanday faktni xotiradan emas,
  [changelog](https://core.telegram.org/bots/api-changelog) dan oling** —
  model bilimi kesim sanasida qotib qoladi, API esa har oyda o'zgaradi.
- [`docs/research/`](docs/research/) — 17 ta raqobatchi botning o'lchangan
  tahlili. Dizayn qarorlarining ko'pi shundan kelib chiqqan.

## Muhitni sozlash

Lokalda:

```bash
uv sync --frozen && source .venv/bin/activate
cp .env.example .env    # BOT_TOKEN va BOOTSTRAP_ADMIN_IDS ni to'ldiring
docker run -d --name tezsaver-redis -p 6399:6379 redis:7-alpine
alembic upgrade head
```

Testlar **haqiqiy** Redis'ga muhtoj (`TEST_REDIS_URL`, standart
`redis://localhost:6399/15`). Server bo'lmasa tegishli testlar o'tkazib
yuboriladi — soxta Redis ishlatilmaydi.

## Sifat darvozalari — commit'dan OLDIN majburiy

```bash
ruff format .        # formatlash
ruff check --fix .   # linting
mypy                 # tip tekshiruvi (qat'iy: disallow_untyped_defs)
vulture app/ tests/vulture_whitelist.py --min-confidence 60   # chaqirilmagan kod
pytest -q --cov=app --cov-fail-under=85   # testlar + qamrov darvozasi
```

Qamrov darvozasi **CI'da ham, hook'da ham** bir xil. Ilgari u faqat
CI'da edi va 2026-09-10 da master yarim kun qizil ketdi: lokal
`pytest -q` yashil, CI esa 83.72% deb yiqilardi.

Bularni eslab qolish shart emas: `.githooks/pre-push` push'dan oldin
o'zi ishlatadi va yiqilsa push'ni to'xtatadi. Bir marta yoqiladi:

```bash
git config core.hooksPath .githooks
```

Faqat hujjat o'zgargan push tekshirilmaydi. Ataylab o'tkazib yuborish —
`git push --no-verify`.

Sekin testlar (load/stress/spike/soak/migratsiya):

```bash
pytest -m slow --override-ini="addopts="
```

Haqiqiy tarmoqli yuklash (YouTube'dan chinakam yuklab, ffmpeg birlashtiruvini
tekshiradi — kunlik smoke-test shu):

```bash
pytest -m network --override-ini="addopts="
```

Jonli Instagram — 2026-09-11 dagi haqiqiy havolalar botning o'z yo'li bilan.
FAQAT QO'LDA: CI runner shu mashinada va har yugurish botning Instagram
kvotasidan ~15 so'rov yeydi. `IG_BURNER_COOKIES` burner cookie fayliga
ko'rsatsa, cookie talab qiladigan holatlar ham sinaladi:

```bash
pytest -m instagram tests/network/test_instagram_live.py
```

`slow`, `network` va `instagram` standart ishga tushirishda o'tkazib yuboriladi.
Bitta toifa: `pytest -m security -q`

## Testlar haqida — muhim qoida

**Mock va stub ishlatilmaydi.** Buning o'rniga:

| Chegara             | Testda nima ishlatiladi                                        |
| ------------------- | -------------------------------------------------------------- |
| Ma'lumotlar bazasi  | Haqiqiy SQLite fayl bazasi (`db_engine` fixture)               |
| Redis               | Haqiqiy Redis serveri (Docker konteyner)                       |
| Telegram Bot API    | Haqiqiy aiohttp server (`tests/support/telegram_server.py`)    |
| ffmpeg              | Haqiqiy ffmpeg, haqiqiy video (`sample_video` fixture)         |
| yt-dlp tarmoq qismi | Parametr qurish tarmoqsiz; haqiqiy yuklash — `network` toifasi |

Bu qoida bejiz emas: `BigInteger` PK muammosi, `session.refresh` yo'qotgan
yangilanish va gate'ning keng `except` bloki — uchalasi ham **faqat** haqiqiy
komponent bilan sinalgani uchun topilgan.

Test toifalari `pyproject.toml` da e'lon qilingan (`--strict-markers`).

## Async generator + sessiya = tuzoq

Sessiyani `yield` lar ORASIDA ushlab turadigan async generator yozmang:

```python
# ❌ Chaqiruvchi `break` qilsa, sessiya GC kelgunicha ochiq qoladi
async with self._session_factory() as session:
    async for chunk in pages(session):
        yield chunk
```

Tashlab ketilgan generatorning `finally` bloki faqat axlat yig'uvchi uni
yakunlaganda ishlaydi. SQLAlchemy'da bu noto'g'ri kontekstda
`greenlet_spawn` chaqirilishiga olib keladi va **butun jarayonning** async
mashinasi buziladi: 2026-09-10 da bitta `pytest` ishchisidagi 508 ta test
setup'da `TypeError: object NoneType can't be used in 'await' expression`
bilan yiqildi. Ishlab chiqarishda esa havzadan ulanish yo'qoladi.

To'g'ri yo'l — har sahifa uchun alohida sessiya (`audience_chunks` shunday
qilingan). Iloji bo'lmasa, chaqiruvchi tomonda `contextlib.aclosing`.

## Kod konvensiyalari

- **Izohlar va docstring'lar — o'zbek tilida.**
- **Barcha funksiyalarda tip annotatsiyasi** (`disallow_untyped_defs = true`).
- Satr uzunligi 100 belgi.
- Async-first: baza va tarmoq bilan ishlash `async def` orqali.
- Xatoliklar `app/shared/core/errors.py` ierarxiyasidan; har birida `message_key`
  bo'lishi va u i18n katalogida mavjud bo'lishi shart (test buni tekshiradi).
- Handler modullari `build_router()` fabrikasini chiqaradi — modul darajasidagi
  `Router` ikkinchi `Dispatcher` ga ulanmaydi.

## Ishga tushirish

```bash
python -m app.main                    # bot
arq app.worker.WorkerSettings         # worker (service.use_worker = true bo'lsa)
```

## Ma'lumotlar bazasi

- `DB_URL` → `mysql+asyncmy://...` — bot, worker **va Alembic** (`DATABASE_URL` ham qabul qilinadi).
- `DB_SYNC_URL` → `mysql+asyncmy://...` — **Alembic emas**: uni faqat
  qobiq skriptlari o'qiydi (`deploy/backup.sh`, `deploy/health.sh`),
  chunki ularga `mysql` mijoziga berish uchun parse qilinadigan shakl
  kerak.

  **Tuzoq.** `migrations/env.py` `DB_URL` ni oladi (muhit o'zgaruvchisi,
  so'ng `.env`). Ya'ni `DB_SYNC_URL=... alembic upgrade head` deb boshqa bazaga
  yo'naltirgandek tuyulgan buyruq aslida **ishlab chiqarish bazasini**
  o'zgartiradi va bu haqda hech narsa demaydi. 2026-09-10 da shu yuz
  berdi: sinov uchun deb ishga tushirilgan migratsiya jonli bazaga
  tushdi (zarar bo'lmadi — qo'shimcha ustun, zaxira ham bor edi).
  Boshqa bazaga yo'naltirish uchun **`DB_URL`** ni bering.
- Birlamchi kalitlar `BigIntPk` turidan: MySQL'da `BIGINT`, SQLite'da
  `INTEGER` (aks holda avtoinkrement ishlamaydi).
- `mysqlclient` **ataylab ishlatilmaydi** — C kompilyator talab qiladi va
  toza konteynerda butun `pip install` ni uzadi. Qayta qo'shmang.

Model o'zgartirsangiz migratsiya yozing; `alembic check` buni tekshiradi va
`tests/integration/test_migrations.py` CI'da yiqiladi.

## Xavfsizlik qoidalari

- `.env` faylini hech qachon o'qimang, ko'rsatmang yoki commit qilmang.
- `configure_logging(..., diagnose=True)` ni ishlab chiqarishda yoqmang — u
  traceback ichidagi tokenlarni log fayliga yozadi.
- Foydalanuvchidan kelgan qiymatlar (ayniqsa `media_id`) fayl nomiga yoki
  jarayon argumentiga tushishidan oldin qat'iy tekshiriladi.
- ffmpeg qobiqsiz chaqiriladi (`create_subprocess_exec`, argumentlar ro'yxati).
- Yangi bog'liqlik versiyasini qat'iy qadang (`==`).

## Git

- Ish to'g'ridan-to'g'ri `master` da olib boriladi (yagona branch).
- Commit'dan oldin to'rtta sifat darvozasi o'tishi shart.
