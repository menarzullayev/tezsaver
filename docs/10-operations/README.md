# 10 — Operations

Kundalik boshqaruv (homiy qo'shish, to'lov tasdiqlash, reklama, nosozliklar): [`operator-qollanma.md`](operator-qollanma.md).

## Muhit

**Bepul sinov davri** — `nsn-pc`.
**Ko'chish triggeri (ADR-010): birinchi homiy to'lovi.** Undan keyin
alohida serverda ishlashi shart.

2026-09-08 da tekshirildi (2026-09-04 dagi o'lchov eskirgan edi):

```
/       366G, 94% band (24G bo'sh)   ← fayl staging + Bot API server shu yerda
/data   98G, 70% band (29G bo'sh)
ffmpeg  6.1.1              ✅
redis-server  7-alpine     ✅ docker (tezsaver-redis, port 6399)
telegram-bot-api           ✅ docker (tezsaver-botapi, 127.0.0.1:8082)
```

Ko'chish variantlari: `hsm.sammu.uz` (vectorguard yonida) yoki media uchun
alohida VPS. Lokal Bot API server RAM va disk talab qilgani uchun alohida
VPS ehtimoli yuqori.

**Disk bosimi — bu mashina yolg'iz emas.** `/` ni boshqa loyihalar ham
ishlatadi (`tezkinobot` migratsiyasi video yozadi, Docker build cache
o'sadi). 2026-09-08 da bir necha soat ichida 28 GB yo'qolgani kuzatildi.
`limits.min_free_disk_mb` (5 GB) ostiga tushsa bot yuklashni rad etadi, va
2 GB lik fayl uchun xom + ffmpeg chiqishi bilan ~4 GB kerak — 3 ta parallel
PRO vazifasi ~12 GB. Ya'ni bo'sh joy 20 GB atrofida bo'lsa chegara yaqin.

## Majburiy monitoring (ADR-006 talabi)

Fallback yo'qligi sababli ekstraktor buzilishi botni to'xtatadi. Shuning uchun:

| # | Tekshiruv | Chastota | Harakat |
|---|---|---|---|
| 1 | Smoke-test: **7 platformadan** 1 tadan havola (ADR-020) | kunlik | yiqilsa — darhol ogohlantirish |
| 2 | `yt-dlp` yangi versiyasi | ~~kunlik~~ **bekor qilindi** | qo'lda `pytest -m network` |
| 3 | `impersonate` target'lar soni > 0 | deploy'da | 0 bo'lsa — Instagram/TikTok o'lik |
| 4 | Kesh hit nisbati | doimiy | keskin tushsa — kesh buzilgan |
| 5 | Navbat uzunligi | doimiy | o'ssa — worker qo'shish |
| 6 | Disk (yuklab olingan fayllar) | doimiy | tozalash siyosati kerak |

### ~~Kunlik smoke-test~~ BEKOR QILINGAN (2026-09-05)

Kunlik avtomatik tekshiruv **o'chirildi** (`tezsaver-healthcheck.timer`
olib tashlandi). Bu ADR-006 dagi "majburiy" talabni ongli ravishda
bekor qiladi — qabul qilingan xavf: platforma buzilsa, buni
foydalanuvchi shikoyati orqali bilib olinadi.

Tekshiruvni **qo'lda** ishga tushirish mumkin:

Asosiy oqim (yt-dlp bilan haqiqiy yuklash + ffmpeg birlashtiruvi) `network`
toifasidagi testlar bilan qoplangan. Kunlik cron shuni ishga tushiradi:

```bash
pytest -m network --override-ini="addopts="
```

Bu testlar tekshiradi:
* impersonate target'lar soni > 0 **va** curl-cffi haqiqiy TLS so'rov yubora oladi
  (faqat ro'yxatni emas — Instagram/TikTok aynan shunga tayanadi);
* YouTube'dan haqiqiy yuklash: fayl hajmi, davomiyligi, formati;
* ffmpeg bestvideo+bestaudio ni birlashtirib, natijada audio oqimi borligi;
* mavjud bo'lmagan media aniq `MediaNotFoundError` berishi.

TikTok/Instagram testlari havola eskirsa o'tkazib yuboriladi (skip), yiqilmaydi
— bu tarmoq holati, kod xatosi emas.

### 3-band uchun tez tekshiruv (deploy'da)

```python
from yt_dlp import YoutubeDL

with YoutubeDL({"quiet": True}) as ydl:
    n = len(ydl._get_available_impersonate_targets())
assert n > 0, "curl-cffi yo'q — Instagram/TikTok ishlamaydi"
```

2026-09-04 holatiga: **31 ta target** mavjud va impersonation TLS so'rovi
tasdiqlandi (example.com → 200).

## TikTok O'zbekistonda bloklangan

TikTok O'zbekistonda 2021-yil iyulidan beri bloklangan. 2026-09-04 da
nsn-pc'da o'lchandi:

| Manzil | Natija |
| --- | --- |
| `tiktok.com` | DNS ✅, TCP 443 ✅, HTTPS **timeout** → SNI bo'yicha DPI |
| `tiktokcdn-us.com` (video CDN) | bloklangan |
| `tikwm.com` API | ishlaydi, lekin faqat metadata |
| tikwm `/video/media/play/…` | `302` → o'sha bloklangan CDN |

Oddiy `curl` ham yiqiladi, ya'ni bu curl-cffi yoki impersonation muammosi
**emas**. Uchinchi tomon API'lari ham yordam bermaydi: video baytlari baribir
bloklangan CDN'dan keladi.

**Joriy yechim:** `platforms.enabled` dan `tiktok` olib tashlangan —
foydalanuvchi bir zumda aniq xabar oladi. Reyestrdagi **sukut o'zgartirilmagan**:
blokirovka joyga xos, chet eldagi serverda TikTok ishlashi kerak.

Serverga ko'chganda `tiktok` ni qaytarib qo'ying:

```
/admin → sozlamalar → platforms.enabled
```

**Ogohlantirish:** chet eldagi serverga ko'chish YouTube'ni buzishi mumkin —
YouTube data-markaz IP'larini bloklaydi ("Sign in to confirm you're not a
bot"). Ko'chgandan keyin `pytest -m network` ni albatta ishga tushiring.

## Tashqi to'lov sahifasi

`tezsaver-pay.bugvector.uz` (ikki darajali subdomen — Cloudflare Universal
SSL cheklovi tufayli uch darajali nom ishlamaydi). Cloudflare tunnel orqali
ichki xizmatga ulanadi.

## Qo'lda tasdiqlash navbati (ADR-015)

P2P to'lovlar admin tomonidan qo'lda tasdiqlanadi. Talablar:

* Kutilayotgan to'lovlar admin panelda ko'rinsin
* Yangi chek kelganda adminga bildirishnoma
* Javob vaqtini kuzatish — u PRO konversiyasiga bevosita ta'sir qiladi

## Qabul qilingan qarorlar (2026-09-05)

Quyidagilar **ongli ravishda** qilinmaydi. Ular unutilgan emas — rad etilgan.

| Nima | Qaror | Sabab / qabul qilingan xavf |
| --- | --- | --- |
| MySQL zaxirasi | qilinmaydi | Baza yo'qolsa foydalanuvchi, to'lov va homiy yozuvlari qaytmaydi |
| Kunlik smoke-test | qilinmaydi | ADR-006 riski yumshatilmagan: platforma buzilsa shikoyatdan bilinadi |
| Disk ogohlantirishi | qilinmaydi | Qo'lda kuzatiladi. O'lchandi: bot 300 MB dan kam egallaydi (`data` 12 KB, baza 1.6 MB) — disk to'lishining sababi bot emas |
| Serverga ko'chish | ~1 oy kechiktirildi | Avval foydalanuvchi to'plansin |
| Click / Payme | kechiktirildi | **Yuridik shaxs (MChJ/YaTT) talab qiladi** — hozircha yo'q. Stars shaxs sifatida ham ishlaydi |
| Lokal Bot API | kechiktirildi | 50 MB chegarasi qabul qilindi (~7 daqiqalik 720p) |

## Ishdan chiqqanda ogohlantirish

`tezsaver.service` da `OnFailure=tezsaver-alert.service`. Bot yiqilsa
adminlarga darhol Telegram xabari boradi: vaqt, sabab va oxirgi 8 qator
jurnal. `Restart=always` uni qayta ko'taradi — ogohlantirish esa buni
kimdir bilishini ta'minlaydi.

Token `deploy/alert.sh` ichida `.env` dan o'qiladi, ya'ni u systemd unit
faylida ham, jurnalda ham ko'rinmaydi.

Sinash:

```bash
sudo kill -9 $(systemctl show tezsaver -p MainPID --value)
```

## Zaxira — kunlik dump (2026-09-08 dan qayta yoqildi)

**2026-09-05 da bekor qilingan edi.** O'shandagi asos: yo'qoladigan narsa
asosan `MediaCache`, u esa qayta yuklab olinadi.

**2026-09-08 da qaror qaytarildi.** Asos o'zgardi: bazada endi **haqiqiy
to'lov yozuvlari** bor. Eski qarorning o'z matni buni allaqachon tan olgan
edi — "foydalanuvchi, to'lov va homiy yozuvlari ham yo'qoladi" — lekin
o'shanda to'lov yo'q edi, shuning uchun bu nazariy qolgandi. Endi emas:
to'lov tarixi va PRO huquqlari `MediaCache` dan farqli o'laroq **qayta
tiklanmaydi**.

Sozlash, tiklash buyrug'i va sinov natijasi: [`deploy/README.md`](../../deploy/README.md).
Qisqacha: har kuni 04:30 da `mysqldump`, 7 kunlik rotatsiya, olinmasa
Telegram xabari. Tiklash 2026-09-08 da alohida bazaga sinab ko'rildi.

**Hal bo'lmagan qism.** Zaxira o'sha diskda yotadi — noto'g'ri `DELETE` dan
himoya qiladi, disk yiqilishidan emas. Serverga ko'chishda nusxani boshqa
xostga chiqarish kerak.

* `.env` — hech qachon repozitoriyaga tushmasin (CI da tekshiriladi).

## Sifat darvozalari

Har o'zgarishdan keyin:

```bash
.venv/bin/ruff format --check . && .venv/bin/ruff check . && .venv/bin/mypy && .venv/bin/pytest -q
```

CI: Python 3.11 va 3.12, `.env` sizib chiqmaganini tekshirish.

**CI qachon ishlaydi (2026-09-08 dan).** Private repo Actions daqiqalarini
yeydi, shuning uchun:

* Faqat hujjat (`docs/**`, `*.md`) o'zgargan push — CI **ishlamaydi**.
  Kod bilan aralash commit odatdagidek to'liq tekshiriladi.
* Yuklama/stress/soak va tarmoq testlari har push'da **emas**: haftada bir
  marta (yakshanba 02:00 UTC) va qo'lda chaqirilganda. Relizdan oldin
  Actions sahifasidan **Run workflow** bilan chaqiring.
* Lint, tip va tez testlar har kod push'ida ishlaydi — bu o'zgarmadi.
* **Maxfiylik tekshiruvi alohida faylda** (`.github/workflows/secrets.yml`)
  va hech qanday yo'l filtri yo'q: u har push'da, har branch'da ishlaydi.
  Sabab — `.env` hujjat commiti bilan birga ham qo'shilishi mumkin, ya'ni
  aynan `paths-ignore` o'tkazib yuboradigan holatda. Test buni majburlaydi
  (`test_secret_check_is_never_skipped_by_a_path_filter`).

Lokal darvozalar baribir har commitdan oldin bajariladi, ya'ni CI ikkinchi
qatlam: u muhit farqini (3.11 ↔ 3.12) va `.env` sizib chiqishini tutadi.

### CI qayerda ishlaydi — self-hosted runner (2026-09-08 dan)

GitHub'ning o'z runnerlari **to'xtatildi**: private repolar Actions
daqiqalarini yeydi va hisob limitiga yetdi ("The job was not started because
recent account payments have failed or your spending limit needs to be
increased"). Kutish ham, to'lash ham variant emas edi.

Yechim: **self-hosted runner nsn-pc da**. O'z mashinangizda ishlagan Actions
bepul va cheksiz, private repo uchun ham.

```bash
sudo /home/nsn/actions-runner-tezsaver/svc.sh status
sudo /home/nsn/actions-runner-tezsaver/svc.sh restart
```

Xizmat: `actions.runner.menarzullayev-tezsaver.nsn-pc.service` (enabled,
`nsn` foydalanuvchisi ostida).

**Nima o'zgardi va nima yo'qoldi.** Redis konteyneri ko'tarilmaydi —
`tezsaver-redis` doimiy ishlab turibdi va 6399 ni band qilgan. ffmpeg
o'rnatilmaydi, faqat borligi tekshiriladi: shaxsiy mashinaga CI paket
o'rnatmasligi kerak. Eng muhimi — **CI endi muhit mustaqilligini bermaydi**:
u ishlab chiqish mashinasida, o'sha kutubxonalar bilan ishlaydi. Python
3.11/3.12 matritsasi va `.env` tekshiruvi qoladi, "menda ishlayapti"
muammosini tutish esa yo'qoladi.

CI faqat nsn-pc yoqiq bo'lganda ishlaydi.

### Push'dan oldingi hook

`.githooks/pre-push` to'rtta darvozani push'dan oldin majburiy qiladi.
Bir marta yoqiladi:

```bash
git config core.hooksPath .githooks
```

Faqat hujjat o'zgargan push tekshirilmaydi (CI'dagi mantiq bilan bir xil).
Ataylab o'tkazib yuborish: `git push --no-verify`.
