# Xavfsizlik

## Xabar berish

Zaifliklarni ochiq issue orqali yubormang.

1. **Tavsiya etiladi:** GitHub'da repo'ning **Security** tabi → **Report a vulnerability** (private vulnerability reporting, 2026-12-10 dan yoqilgan).
2. Muqobil: repo egasiga shaxsan xabar (bog'lanish ma'lumotlari GitHub profilida).

Xabar: muammo, qadamlar, ta'sir.

## Sirlar

- Token, parol, DSN va ping kalitlari repozitoriyaga kirmaydi. `.env` `.gitignore`
  da; shifrlangan fayllar `secrets/*.sops.yaml` (qoida: `secrets/README.md`).
- Loglarda token, parol, telefon va `init_data` maskalanadi (`logging_setup.py`).
- Sentry'ga lokal o'zgaruvchilar, breadcrumb va foydalanuvchi ma'lumoti yuborilmaydi.
- Ishlab chiqarishda `LOG_DIAGNOSE` majburan o'chiq.

## Yangi versiya

Xavfsizlik tuzatishlari eng so'nggi `master` ga tushadi; eski versiyalar qo'llab-quvvatlanmaydi.
