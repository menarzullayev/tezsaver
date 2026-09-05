# nsn-pc lokal deploy

Birinchi ishga tushirish 2026-09-04 da bajarildi. Bu yerda takrorlash uchun
zarur qadamlar.

## Talablar (nsn-pc'da allaqachon bor)

* MySQL 8.0 — `tezsaver_db` bazasi va `tezsaver` foydalanuvchisi
* Redis — `tezsaver-redis` konteyneri, port 6399 (bot db 0, testlar db 15).
  Yaratish: `deploy/redis.sh` (restart siyosati, nomlangan volume, AOF —
  uchalasi ham shart; skript ichida sabab yozilgan)
* `.venv` — `pip install -r requirements.txt`

## Qadamlar

```bash
# 1. Token (BotFather'dan). .env allaqachon tayyor, faqat shu qator to'ldiriladi.
#    Fayl 600 huquqda va .gitignore da.
nano /home/nsn/Telegram/tezsaver/.env      # BOT_TOKEN=... ni to'ldiring

# 2. Sxema
.venv/bin/alembic upgrade head

# 3. Servis
sudo cp deploy/tezsaver.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tezsaver
```

## Boot tartibi

Servis `After=docker.service` deydi, lekin bu Docker *daemoni* ko'tarilganini
bildiradi, konteyner tayyorligini emas. Bot Redis'dan oldin ishga tushsa
ulanish xatosi bilan yiqiladi va systemd 10 soniyadan keyin qayta uradi
(`Restart=always`, `RestartSec=10`) — bu ataylab, qo'shimcha kutish
mexanizmi yozilmagan.

## Kunlik salomatlik tekshiruvi

```bash
sudo cp deploy/tezsaver-alert.service /etc/systemd/system/
sudo systemctl daemon-reload
```

`tezsaver.service` dagi `OnFailure=` bot yiqilganda adminlarga darhol Telegram
xabari yuboradi (vaqt, sabab, oxirgi 8 qator jurnal). Token `.env` dan
o'qiladi — unit faylda ham, jurnalda ham ko'rinmaydi.

Kunlik salomatlik tekshiruvi **2026-09-05 da bekor qilindi**; tekshiruvni
qo'lda ishga tushirish mumkin: `pytest -m network --override-ini="addopts="`.

## Tekshirish

```bash
systemctl status tezsaver
journalctl -u tezsaver -f
```

Botga `/start` yuboring. Admin panel: `/admin` (BOOTSTRAP_ADMIN_IDS dagi
foydalanuvchilar uchun).

## Fayl hajmi haqida

`BOT_API_URL` bo'sh — Telegram'ning rasmiy serveri ishlatiladi va chegara
avtomatik **50 MB** ga tushadi (`limits.max_file_size_mb` 2000 bo'lsa ham).
2 GB uchun lokal Bot API serveri kerak (ADR-004), keyin `.env` da
`BOT_API_URL=http://localhost:8081` ko'rsatiladi.

## To'lov usullari

Sukut bo'yicha faqat **Stars** ko'rinadi. Click/Payme/P2P mos secret yoki
karta raqami kiritilgunicha menyuda chiqmaydi — admin panelda
`payments.click_secret`, `payments.p2p_card_number` va h.k. to'ldirilsa
usul o'zi paydo bo'ladi.

## Lokal Bot API serveri (2 GB)

Rasmiy Bot API **yangi** faylni 50 MB dan katta qilib yuklashga ruxsat bermaydi.
`file_id` bilan yuborishda esa chegara yo'q — o'lchandi: **332 MB, 0.22 soniya**,
rasmiy API orqali. Ya'ni bu server faqat **birinchi marta qo'lga kiritish**
uchun kerak; keyin fayl abadiy va bepul tarqaladi.

```bash
# 1. api_id / api_hash ni .env ga qo'ying (https://my.telegram.org)
nano .env          # TELEGRAM_API_ID= va TELEGRAM_API_HASH=

# 2. Bulutdan chiqish — SHART. Aks holda Telegram update'larni
#    lokal serverga emas, bulutga yuboradi.
curl -s "https://api.telegram.org/bot<TOKEN>/logOut"

# 3. Serverni ko'tarish
./deploy/bot-api.sh

# 4. .env: BOT_API_URL=http://localhost:8081
#    va admin panelda limits.max_file_size_mb = 2000
sudo systemctl restart tezsaver
```

**Bilish kerak:**

* `logOut` dan keyin **10 daqiqa** bulutga qaytib bo'lmaydi.
* Lokal serverda ishlayotganda konteyner o'chsa, bot ham o'chadi — bulutga
  avtomatik qaytmaydi.
* Orqaga qaytish: lokal serverda `logOut`, 10 daqiqa kutish, `BOT_API_URL` ni
  bo'shatish.
