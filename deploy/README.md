# nsn-pc lokal deploy

Birinchi ishga tushirish 2026-09-04 da bajarildi. Bu yerda takrorlash uchun
zarur qadamlar.

## Talablar (nsn-pc'da allaqachon bor)

* MySQL 8.0 — `tezsaver_db` bazasi va `tezsaver` foydalanuvchisi
* Redis — `tezsaver-redis` konteyneri, port 6399 (bot db 0, testlar db 15).
  Yaratish: `deploy/redis.sh` (restart siyosati, nomlangan volume, AOF —
  uchalasi ham shart; skript ichida sabab yozilgan)
* Servis muhiti: `/home/nsn/.local/share/tezsaver/venv` (`deploy/tezsaver.service` shu python'dan ishlaydi).
  Sinxronlash: `UV_PROJECT_ENVIRONMENT=/home/nsn/.local/share/tezsaver/venv uv sync --frozen --no-dev`

## Qadamlar

```bash
# 1. Token (BotFather'dan). .env allaqachon tayyor, faqat shu qator to'ldiriladi.
#    Fayl 600 huquqda va .gitignore da.
nano /home/nsn/Telegram/tezsaver/.env      # BOT_TOKEN=... ni to'ldiring

# 2. Sxema (servis muhiti alembic'i)
/home/nsn/.local/share/tezsaver/venv/bin/alembic upgrade head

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

## Bazaning zaxira nusxasi

```bash
sudo cp deploy/tezsaver-backup.service deploy/tezsaver-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tezsaver-backup.timer
```

Har kuni 04:30 da `mysqldump` olinadi, gzip qilinadi va
`/home/nsn/backups/tezsaver/` ga yoziladi; 7 kundan eskisi o'chiriladi.
`Persistent=true` — kompyuter o'chiq bo'lgan bo'lsa, yoqilganda o'tkazib
yuborilgan zaxira olinadi. Zaxira olinmasa `OnFailure=` orqali xuddi bot
yiqilgandagidek Telegram xabari keladi.

Baza paroli `.env` dan o'qiladi va `mysqldump` ga vaqtinchalik 600-huquqli
defaults-fayl orqali beriladi — buyruq qatorida berilsa `ps` da hammaga
ko'rinardi. `--single-transaction` tufayli bot ishlab turaveradi.

Tiklash:

```bash
zcat /home/nsn/backups/tezsaver/tezsaver-YYYYMMDD-HHMMSS.sql.gz | mysql tezsaver_db
```

**Sinalmagan zaxira zaxira emas.** 2026-09-08 da tiklash alohida bazaga
sinab ko'rildi: 16 jadval, 50 indeks, barcha qator sonlari jonli baza bilan
mos tushdi. Yangi migratsiyadan keyin shu sinovni takrorlash tavsiya etiladi.

Zaxira **o'sha diskda** yotadi — bu faqat "noto'g'ri `DELETE`" va "jadval
buzildi" holatlaridan himoya qiladi, disk yiqilishidan emas. Serverga
ko'chishdan keyin nusxani boshqa xostga chiqarish kerak.

## Tekshirish

```bash
systemctl status tezsaver
journalctl -u tezsaver -f
```

Botga `/start` yuboring. Admin panel: `/admin` (BOOTSTRAP_ADMIN_IDS dagi
foydalanuvchilar uchun).

## Fayl hajmi haqida

`BOT_API_URL` **bo'sh qoldirilsa** Telegram'ning rasmiy serveri ishlatiladi va
chegara `limits.max_file_size_mb` qiymatidan qat'i nazar **50 MB** ga tushadi.
2 GB uchun lokal Bot API serveri kerak (ADR-004).

Hozirgi holat quyidagi "Lokal Bot API serveri" bo'limida — **yoqilgan**.
Chalkashmaslik uchun port va holat faqat o'sha yerda yoziladi.

## To'lov usullari

Sukut bo'yicha faqat **Stars** ko'rinadi. Click/Payme/P2P mos secret yoki
karta raqami kiritilgunicha menyuda chiqmaydi — admin panelda
`payments.click_secret`, `payments.p2p_card_number` va h.k. to'ldirilsa
usul o'zi paydo bo'ladi.

## Lokal Bot API serveri (2 GB) — YOQILGAN

`BOT_API_URL=http://localhost:8082`, konteyner `tezsaver-botapi`
(`127.0.0.1:8082` → konteyner ichida `8081`). Faqat localhost'ga bog'langan —
tekshirildi 2026-09-08.
2026-09-05 da o'tkazildi va o'lchandi: **206 MB, 1080p, ~50 soniya**
(yuklab olish + yuborish). Undan oldingi eng katta fayl 20 MB edi.

Chegara **2000 MB** — bu Telegram'ning qat'iy shifti, 4 GB emas: TDLib
muallifi tdlib/telegram-bot-api#583 da tushuntirganidek, 2000 MB dan
oshirish uchun hisob Premium bo'lishi kerak, bot esa Premium bo'la olmaydi.

`file_id` bilan qayta yuborishda chegara umuman yo'q (o'lchandi: 332 MB,
0.22 s) — ya'ni bu server faqat **birinchi marta** qo'lga kiritish uchun.

### Nima qilingan

```
1. .env: TELEGRAM_API_ID / TELEGRAM_API_HASH   (my.telegram.org)
2. curl https://api.telegram.org/bot<TOKEN>/logOut     ← bulutdan chiqish
3. ./deploy/bot-api.sh                                 ← 127.0.0.1:8082
4. .env: BOT_API_URL=http://localhost:8082
5. sudo systemctl restart tezsaver
```

Port **8082**, chunki 8081 da `tezkinobot/stream-proxy` dan qolgan
dekomissiya qilingan konteyner turibdi (unga tegilmadi).

### Diskni himoya qilish

`limits.min_free_disk_mb` (sukut **5000**) — bo'sh joy shundan kam bo'lsa
yuklash **boshlanmaydi**. Sabab: yt-dlp video va audioni alohida yuklab
birlashtiradi, ya'ni vaqtincha ~2 barobar joy kerak; sakkizta parallel ish
2000 MB bilan 32 GB gacha yeyishi mumkin. Disk to'lsa MySQL ham yiqiladi.
`0` — tekshiruvni o'chiradi. Admin panelda, restartsiz o'zgaradi.

### Orqaga qaytarish

```bash
curl -s "http://localhost:8082/bot<TOKEN>/logOut"   # lokal serverdan chiqish
# .env dan BOT_API_URL ni olib tashlang, 10 daqiqa kuting, keyin:
sudo systemctl restart tezsaver
docker rm -f tezsaver-botapi
```

`logOut` dan keyin **10 daqiqa** ikkinchi tomonga o'tib bo'lmaydi.

### Probe portlari (monitoring)

Bot `127.0.0.1:9110`, worker `127.0.0.1:9111` da `/health`, `/ready`, `/metrics` beradi.
Port band bo'lsa jarayon ishlashda davom etadi, `probe_server_failed` xatosi Sentry'ga ham boradi.
`8081` va `8082` boshqa xizmatlarga berilgan (`README` yuqorida), shuning uchun bu portlar tanlangan.

## Deploy eslatmasi: hozir ishlayotgan versiyadan keyin nima o'zgaradi

Ishlayotgan versiyadan keyingi o'zgarishlar (PR1–PR4 ro'yxati: `CHANGELOG.md`).

**Yangi muhit o'zgaruvchilari (`.env`):**
- `LOG_FORMAT` — `json` (standart). `console` faqat mahalliy uchun.
- `SENTRY_DSN` — bo'sh qoldirish mumkin (xato hisoboti o'chiq).
- `HC_PING_KEY` — bo'sh qoldirish mumkin (heartbeat tsikli ishlaydi, ping yuborilmaydi).
- `PROBE_PORT=9110` (bot), `WORKER_PROBE_PORT=9111` (worker) — faqat `127.0.0.1`.

**Ishlatilmaydigan (olib tashlangan):** `LOG_FILE_PATH` — eski `.env` da qolsa ham start to'xtamaydi
(e'tiborsiz qoldiriladi). Eski `logs/` fayllari egasi tomonidan o'chiriladi.

**Loglar:** stdout → `journald`. Saqlash muddati `journald` ning `SystemMaxUse` sozlamasiga bog'liq
(kun soni emas). Ogohlantirish va xatolarni filtrlash (`-p warning` bizning darajalarni ushlamaydi):

```bash
journalctl -u tezsaver -o cat | grep -E '"level": ?"(warning|error|critical)"'
```

**Portlar:** 9110 (bot) va 9111 (worker) band bo'lsa jarayon baribir ishlaydi, `probe_server_failed`
xatosi yoziladi.

**sops:** `secrets/README.md`. Serverda sops versiyasini tekshiring (`age1pq...` qabul qiluvchi).

**Start'dan keyin tekshiruv (ishlatilgan buyruqlar):**

```bash
systemctl status tezsaver --no-pager
curl -fsS http://127.0.0.1:9110/health        # tirik
curl -fsS http://127.0.0.1:9110/ready         # tayyor (baza, Redis, getMe)
curl -fsS http://127.0.0.1:9110/metrics | head
journalctl -u tezsaver -n 50 -o cat
```

Worker uchun `9111` portini ishlating. `/ready` 503 bersa, javobdagi maydonlarni ko'ring (`db`, `redis`, `telegram`).

**Ochiq qaror (egasi tasdiqlashi kerak):** kampaniya yuborish jarayonida bot to'xtasa,
kampaniya `RUNNING` holatida qoladi va hech qachon davom ettirilmaydi (hozirgi xatti-harakat
o'zgartirilmagan). Yarim yuborilgan kampaniya uchun admin qo'lda qayta boshlashi yoki bekor qilishi
kerak; avtomatik davom ettirish keyingi PR da, egasi qarori bilan.

**Yangilash tartibi (har doim shu tartibda; buyruqlar serverda HALI ISHLATILMAGAN):**

1. Zaxira: `deploy/backup.sh` (yoki `tezsaver-backup.service`) ishga tushiriladi va natija tekshiriladi.
2. Kod: `git fetch && git checkout <yangi-sha>` (ishchi nusxa `/media/nsn/Shared/Linux/Telegram/tezsaver`).
3. Bog'liqliklar servis muhitiga: `UV_PROJECT_ENVIRONMENT=/home/nsn/.local/share/tezsaver/venv uv sync --frozen --no-dev`.
4. Sxema: `/home/nsn/.local/share/tezsaver/venv/bin/alembic upgrade head`. Yangi migratsiya bo'lmasa bu no-op.
5. Unit fayllar o'zgargan bo'lsa: `sudo cp deploy/tezsaver*.service deploy/tezsaver*.timer /etc/systemd/system/` (faqat o'zgarganlari), keyin `sudo systemctl daemon-reload`.
6. Qayta ishga tushirish: `sudo systemctl restart tezsaver`. `tezsaver-sweep` va `tezsaver-maintenance` oneshot servislar, taymer ularni har safar yangi kod bilan ishga tushiradi; ularni qo'lda restart qilish shart emas.
7. Tekshiruv: pastdagi buyruqlar.

**Ma'lumotlar bazasi:** shu PR da yangi migratsiya fayli yo'q (`migrations/versions` ga oxirgi
qo'shilish pre-L3 bazaga nisbatan; faqat `migrations/env.py` import yo'li o'zgargan). Ishlayotgan
versiya qaysi migratsiyada ekanini serverda `alembic current` bilan tekshiring. Migratsiya qo'shilgan
bo'lsa, `upgrade head` dan oldin zaxira shart.

**Orqaga qaytarish (rollback):**

1. Zaxira (yangi sxema o'zgarish bo'lgan bo'lsa majburiy).
2. Eski commit'ga qaytish: `git checkout <oldingi-sha>` (yoki `git revert` — tarix saqlanadi).
3. Eski kodning bog'liqliklarini servis muhitiga qayta sinxronlash (3-qadam), chunki eski `pyproject.toml` boshqacha bo'lishi mumkin.
4. Sxema: agar yangi versiya migratsiya qo'shgan bo'lsa, `alembic downgrade <eski-revision>` ni avtomatik bajarmang. Avval `alembic current` va `alembic history` ni ko'ring, egasidan tasdiq oling.
5. Unit fayllar eskisiga qaytgan bo'lsa, `daemon-reload` qiling.
6. `sudo systemctl restart tezsaver` va tekshiruv. Restart xatosini yashirmang: buyruq muvaffaqiyatsiz bo'lsa, `systemctl status tezsaver` va `journalctl -u tezsaver -n 100` ni ko'ring.

Rollback'dan keyin `journalctl` dagi loglar saqlanadi. Rollback'dan oldin `.env` ni o'zgartirmang
(yangi kalitlar eski kodga zarar qilmaydi).

**Serverda bajarilmagan:** yuqoridagi barcha buyruqlar bu PR da NOT RUN. Serverda hech narsa ishga tushirilmagan.

_Eslatma: bu buyruqlarning bir qismi ushbu PR da lokal ishga tushirilmagan (serverda emas). Ishga tushirilgani
va ishlamagani PR body'da belgilangan._
