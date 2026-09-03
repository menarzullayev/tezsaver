# TezSaver_Bot

Telegram bot — YouTube, Instagram va boshqa platformalardan video hamda audio yuklab beradi.

> **Holat:** erta bosqich. Hozircha konfiguratsiya qatlami, testlar va ishlab chiqish
> infratuzilmasi tayyor. Bot mantig'i (handler'lar, DB modellari, yuklovchi servis)
> hali yozilmagan.

## Texnologiyalar

| Soha | Kutubxona |
| --- | --- |
| Telegram API | `aiogram` 3 |
| Ma'lumotlar bazasi | `SQLAlchemy` 2 (async) + MySQL (`aiomysql`), migratsiyalar — `alembic` |
| Media | `yt-dlp`, `ffmpeg-python`, `Pillow` |
| Konfiguratsiya | `pydantic-settings`, `python-dotenv` |
| Loglash | `loguru`, `rich` |

## Talablar

* Python **3.11+**
* MySQL 8 serveri
* FFmpeg (`ffmpeg` `PATH` da bo'lishi yoki `FFMPEG_BINARY_PATH` ko'rsatilishi kerak)

## O'rnatish

```bash
git clone https://github.com/menarzullayev/tezsaver.git
cd tezsaver

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements-dev.txt   # ishlab chiqish uchun
# yoki faqat ishlatish uchun:  pip install -r requirements.txt

cp .env.example .env
```

So'ng `.env` faylida kamida `BOT_TOKEN` ni to'ldiring (BotFather'dan olinadi) va
ma'lumotlar bazasi URL'larini o'zingizning serveringizga moslang.

## Konfiguratsiya

Barcha sozlamalar `.env` orqali beriladi — to'liq ro'yxat va izohlar
[`.env.example`](.env.example) faylida. Kod ichida:

```python
from app.config.settings import get_settings

settings = get_settings()
print(settings.MEDIA_DOWNLOAD_DIR)
```

Ikkita ma'lumotlar bazasi URL'i bor:

* `DB_URL` — `mysql+aiomysql://…`, bot runtime'i uchun (asinxron).
* `DB_SYNC_URL` — `mysql+pymysql://…`, faqat Alembic migratsiyalari uchun.

## Ishlab chiqish

```bash
ruff format .        # formatlash
ruff check --fix .   # linting
mypy                 # tip tekshiruvi
pytest -q            # testlar
```

To'rttasi ham CI'da tekshiriladi — commit'dan oldin lokalda ishga tushiring.

## Loyiha tuzilmasi

```
app/
  config/settings.py     # pydantic-settings asosidagi konfiguratsiya
tests/                   # pytest testlari
docs/                    # tahliliy hujjatlar
analysis_reports/        # test.py generatsiya qilgan kutubxona tahlillari (kod emas)
test.py                  # yordamchi skript: kutubxona API'sini tahlil qiladi
.claude/                 # Claude Code sozlamalari va SessionStart hook'i
```

## Hujjatlar

* [**Professional Telegram botlar qanday qurilyapti**](docs/professional-bot-arxitekturasi.md) —
  dunyo amaliyoti bo'yicha tadqiqot: Telegram platformasi cheklovlari, arxitektura
  naqshlari, yt-dlp bilan ishlashning nozik joylari, to'lov siyosati, huquqiy xavflar
  va loyihamiz uchun bosqichma-bosqich yo'l xaritasi.

## Litsenziya

Litsenziya hali belgilanmagan.
