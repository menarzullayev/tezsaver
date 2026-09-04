# TezSaver_Bot — Claude uchun yo'riqnoma

Telegram bot: YouTube, Instagram va boshqa platformalardan video/audio yuklab beradi.
Stek: **Python 3.11+**, aiogram 3, SQLAlchemy 2 (async) + MySQL, yt-dlp + FFmpeg,
pydantic-settings, loguru.

## Loyihaning hozirgi holati — DIQQAT

Loyiha **erta bosqichda**. Hozircha faqat konfiguratsiya qatlami yozilgan:

| Mavjud | Hali yo'q |
| --- | --- |
| `app/config/settings.py` — sozlamalar | Bot entrypoint (`app/main.py`) |
| `tests/` — konfiguratsiya testlari | aiogram handler'lari, middleware |
| Tooling (ruff/mypy/pytest/CI) | DB modellari, Alembic migratsiyalari |
| | yt-dlp yuklovchi servisi, to'lov integratsiyalari |

**Mavjud bo'lmagan modullarni mavjud deb hisoblamang.** Yangi qatlam yozishdan oldin
haqiqatan ham fayl borligini tekshiring.

## Rejalashtirish uchun asosiy manba

Yangi qatlam (handler, servis, to'lov, yuklovchi) loyihalashdan **oldin**
[`docs/professional-bot-arxitekturasi.md`](docs/professional-bot-arxitekturasi.md)
ni o'qing. Unda dunyo amaliyoti bo'yicha tadqiqot va loyihamizning aniqlangan
bo'shliqlari ro'yxati bor. Ayniqsa muhim:

* Telegram raqamli tovarlar uchun **faqat Stars** ga ruxsat beradi — hozirgi
  Click/Payme rejasi qayta ko'rib chiqilishi kerak;
* Instagram/TikTok uchun `yt-dlp[curl-cffi]` shart (hozir o'rnatilmagan);
* `file_id` keshi — eng katta samara beradigan optimizatsiya;
* uzoq yuklashlar handler ichida emas, navbat (queue) orqali bajarilishi kerak.

## Muhitni sozlash

Remote (Claude Code on the web) sessiyalarida `.claude/hooks/session-start.sh`
avtomatik ishlaydi: `.venv` yaratadi va `requirements-dev.txt` ni o'rnatadi.
`PATH` ga `.venv/bin` qo'shiladi, shuning uchun `pytest`/`ruff`/`mypy` to'g'ridan-to'g'ri ishlaydi.

Lokalda qo'lda:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # keyin BOT_TOKEN ni to'ldiring
```

## Sifat darvozalari — commit'dan OLDIN majburiy

Har bir o'zgarishdan keyin to'rttasini ham ishga tushiring. Barchasi toza bo'lishi shart:

```bash
ruff format .        # formatlash
ruff check --fix .   # linting
mypy                 # tip tekshiruvi (qat'iy: disallow_untyped_defs)
pytest -q            # testlar
```

Bitta test: `pytest tests/test_settings.py::TestAdminIds -q`

## Kod konvensiyalari

* **Izohlar va docstring'lar — o'zbek tilida.** Mavjud kod shunday; buni saqlang.
* Kod izohlarida `NEW-101`, `UPD-102`, `INFO-103` kabi teglar ishlatiladi — yangi
  qo'shganda shu uslubga rioya qiling.
* **Barcha funksiyalarda tip annotatsiyasi bo'lishi shart** (`disallow_untyped_defs = true`).
* Satr uzunligi 100 belgi (`ruff format` avtomatik boshqaradi).
* Async-first: DB va tarmoq bilan ishlash `async def` orqali.

## Konfiguratsiya bilan ishlash

```python
from app.config.settings import get_settings

settings = get_settings()   # keshlanadi, loglashni sozlaydi
```

* `from app.config.settings import settings` ham ishlaydi (dangasa yuklash), lekin
  yangi kodda `get_settings()` ni afzal ko'ring.
* Modulni import qilish **yon ta'sirsiz** — bu holatni buzmang. Import paytida
  `.env` o'qish yoki `exit()` chaqirish taqiqlanadi.
* Yangi sozlama qo'shsangiz: `Settings` ga maydon **va** `.env.example` ga qator qo'shing.
* Maxfiy qiymatlar uchun har doim `SecretStr` ishlating.
* Testlarda sozlama kerak bo'lsa — `make_settings` fixture'idan foydalaning
  (`tests/conftest.py`), u vaqtinchalik papkalar bilan ishlaydi va haqiqiy `.env` ni o'qimaydi.

## Ma'lumotlar bazasi

Ikkita URL bor va ular chalkashtirilmasligi kerak:

* `DB_URL` → `mysql+aiomysql://...` — bot runtime'i (async SQLAlchemy).
* `DB_SYNC_URL` → `mysql+pymysql://...` — faqat Alembic migratsiyalari.

`mysqlclient` **ataylab ishlatilmaydi**: u C kompilyator va MySQL header fayllarini
talab qiladi, CI va konteynerlarda o'rnatilmaydi. Uni qayta qo'shmang.

## Bilib qo'yish kerak bo'lgan cheklovlar

* **FFmpeg web sessiyalarida o'rnatilmagan.** yt-dlp postprocessing'ini uchdan-uchgacha
  sinab bo'lmaydi — bunday kodni unit test bilan (mock orqali) qoplang.
* **MySQL serveri yo'q.** Haqiqiy DB ulanishini talab qiladigan testlar yozmang;
  repozitoriy qatlamini mock qiling yoki SQLite bilan sinang.
* `analysis_reports/` — `test.py` tomonidan generatsiya qilingan ~460 KB matn.
  **Bu papkani o'qimang va grep qilmang** — u kod emas, kontekstni behuda to'ldiradi.

## Xavfsizlik qoidalari

* `.env` faylini hech qachon o'qimang, ko'rsatmang yoki commit qilmang.
* Loglarda token/parol chiqmasligi kerak: `SecretStr` ishlating,
  `setup_logging(..., diagnose=True)` ni ishlab chiqarishda yoqmang.
* Yangi bog'liqlik qo'shsangiz, versiyani qat'iy qadab (`==`) qo'ying.

## Git

* Ish `master` da emas, feature branch'da olib boriladi.
* Commit'dan oldin to'rtta sifat darvozasi o'tishi shart.
