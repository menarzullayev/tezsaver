# O'zgarishlar tarixi

## Unreleased

- Standart qatlamli tuzilish (L3): `app/modules/<feature>/{domain,infrastructure,presentation}`,
  `app/shared`, `app/infrastructure`, `app/presentation`. Eski `app/services`, `app/handlers`,
  `app/models`, `app/config`, `app/i18n`, `app/core` yo'qoldi.
- Matnlar Fluent (`.ftl`) ga ko'chirildi (uz, ru, en, tg).
- Loglash: stdout'ga JSON (`LOG_FORMAT`); fayl rotatsiyasi olib tashlandi (`journald`).
- Monitoring: Healthchecks heartbeat, `/health`, `/ready`, `/metrics` (127.0.0.1), Sentry.
- Xavfsizlik: HTML xabarlarda foydalanuvchi matni ekranlandi; sops qoidalari.
- CI: markaziy workflow `v1.11.1`; diff coverage 80%; required-files.
