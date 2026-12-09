# Secrets (sops + age)

Plaintext secrets never enter git. Only files named `*.sops.yaml` are committed, and only in
encrypted form.

- Encrypt: `sops --encrypt --in-place secrets/<name>.sops.yaml` (the recipient comes from `.sops.yaml`).
- Decrypt for a run: `sops exec-env secrets/<name>.sops.yaml '<command>'`. The private key is read from
  `SOPS_AGE_KEY_FILE` on the machine that runs the command; no secret is printed.
- Every secret the process reads, with its name only: see the table below. Values are never in this file.
- A new secret: add it to a `*.sops.yaml` file, encrypt, commit the encrypted file.
- Rotation: decrypt, change the value, encrypt, deploy; the old value is revoked at its provider.

## Jarayon o'qiydigan sirlar (nomlari; qiymatlar bu yerda yo'q)

| Nom | Qayerda o'qiladi | Izoh |
|---|---|---|
| `BOT_TOKEN` | `app/shared/config/settings.py` | Telegram bot tokeni (majburiy) |
| `DB_URL` | `settings.py` | Asosiy baza ulanishi (MySQL, parolli) |
| `DB_SYNC_URL` | `settings.py` | Alembic/sinxron ulanish (parolli) |
| `REDIS_URL` | `settings.py` | Redis (parol bo'lishi mumkin) |
| `BOT_API_URL` | `settings.py` | Lokal Bot API manzili (sirr emas, lekin ichki) |
| `SENTRY_DSN` | `settings.py` | Sentry DSN (bo'sh bo'lsa xato hisoboti o'chiq) |
| `HC_PING_KEY` | `settings.py` | Healthchecks.io ping kaliti (bo'sh bo'lsa ping yo'q) |

Sanab o'tilmagan / ishlatilmaydigan: Telegram API `api_id` va `api_hash` (kodda o'qilmaydi);
bot-API uchun alohida token yo'q.

To'lov ma'lumotlari (P2P karta raqami va egasi) **env da emas**: ular bazadagi sozlamalarda
(`payments.p2p_card_number`, `payments.p2p_card_holder`) saqlanadi va admin paneldan o'zgaradi.
Provayder tokenlari (Click/Payme) kodda o'qilmaydi.

Anything in this folder that is not `*.sops.yaml` or this README is ignored by git.

## Tekshirish

`sops --version` mashinada; test: `sops --decrypt secrets/<nom>.sops.yaml` (faqat egasi).
