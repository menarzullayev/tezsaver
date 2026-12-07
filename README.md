# TezSaver_Bot

Telegram bot: YouTube, Instagram, TikTok, VK, X (Twitter), Facebook va
Pinterest'dan video va musiqa yuklab beradi.

## Nima bilan ajralib turadi

Bozordagi 17 ta raqobatchi bot o'lchab chiqilgan
([`docs/research/`](docs/research/)). Quyidagilar ularning **birortasida ham
yo'q** yoki faqat bittasida bor:

* **Yuklashlar tarixi** — nima yuklaganingizni ko'rasiz va bir bosishda
  qaytadan olasiz (keshdan, ya'ni bir zumda)
* **Instagram karusel** — barcha elementlar, faqat birinchisi emas
* **Sifat eslab qolinishi** — bir marta tanlaysiz, keyin so'ralmaydi
* **Video kesish** — `00:30 – 01:15`, aniq oraliq bilan

## Barcha sozlamalar admin ixtiyorida

`.env` da faqat 14 ta qiymat bor — bazaga va Redis'ga ulanish uchun.
Qolgan **40 ta sozlama** bazada saqlanadi va Telegram admin paneli orqali
ish vaqtida o'zgartiriladi: limitlar, narxlar, gate slotlari, sifatlar,
platformalar ro'yxati, reklama siyosati, til va boshqalar. Botni qayta ishga
tushirish shart emas.

```
/admin → ⚙️ Sozlamalar → limits → free_daily_downloads → ✏️ → 25
```

## Talablar

* Python 3.14 va [uv](https://docs.astral.sh/uv/)
* MySQL 8+
* Redis 7+
* FFmpeg (kesish va format birlashtirish uchun)
* Ixtiyoriy: lokal [`telegram-bot-api`](https://github.com/tdlib/telegram-bot-api)
  — 50 MB o'rniga 2 GB gacha fayl yuborish uchun

## O'rnatish

```bash
git clone https://github.com/menarzullayev/tezsaver.git
cd tezsaver

uv sync --frozen --no-dev && source .venv/bin/activate

cp .env.example .env
# BOT_TOKEN va BOOTSTRAP_ADMIN_IDS ni to'ldiring

alembic upgrade head
python -m app.main
```

Yuklashlarni alohida jarayonda bajarish uchun (ixtiyoriy):

```bash
arq app.worker.WorkerSettings
# so'ng admin panelda: service → use_worker → ✅
```

## Ishlab chiqish

```bash
uv sync --frozen && source .venv/bin/activate
docker run -d --name tezsaver-redis -p 6399:6379 redis:7-alpine

ruff format . && ruff check --fix . && mypy && pytest -q
```

### Testlar

Testlarda **mock va stub ishlatilmaydi**: haqiqiy SQLite bazasi, haqiqiy
Redis serveri, haqiqiy ffmpeg va Bot API ni amalga oshiruvchi haqiqiy HTTP
server ishlatiladi.

| Toifa | Nimani tekshiradi |
| --- | --- |
| `unit` | Bitta funksiya to'g'ri ishlaydimi |
| `integration` | Komponentlar birga ishlaydimi |
| `e2e` | Foydalanuvchi oqimi boshidan oxirigacha |
| `smoke` | Deploymentdan keyin asosiy narsalar tirikmi |
| `regression` | Tuzatilgan xatolik qaytmadimi |
| `load` / `stress` / `spike` / `soak` | Yuklama ostida va uzoq ishlashda |
| `security` | Hujumlarga chidamlilik |
| `abuse` | Spam va suiiste'molga qarshi himoya |
| `recovery` / `chaos` | Uzilish va tiklanish |
| `compatibility` | Turli baza dialektlari va muhitlar |

```bash
pytest -q                                    # tez testlar
pytest -m security -q                        # bitta toifa
pytest -m slow --override-ini="addopts="     # yuklama testlari
```

## Hujjatlar

* [`docs/`](docs/) — 10 bosqichli loyiha hujjatlari (vision → operations)
* [`docs/07-adr/`](docs/07-adr/) — 20 ta arxitektura qarori
* [`docs/research/`](docs/research/) — raqobatchilar tahlili

## Loyiha tuzilishi

```
app/
├── config/     registry.py — 40 ta dinamik sozlama; settings.py — 14 ta bootstrap
├── core/       baza, Redis, xatoliklar, xizmatlar konteyneri
├── models/     10 ta ORM modeli
├── services/   sozlamalar, kesh, limitlar, gate, yuklovchi, ffmpeg,
│               to'lov, homiy, reklama, navbat
├── handlers/   start, yuklash, gate, sozlamalar, tarix, PRO, to'lov, homiy, admin
├── i18n/       uz / ru / en
├── main.py     bot entrypoint
└── worker.py   arq worker
```
