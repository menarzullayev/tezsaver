#!/usr/bin/env bash
# Lokal Telegram Bot API serverini ishga tushiradi (2 GB fayl chegarasi).
#
# Nima uchun kerak: rasmiy Bot API yangi faylni 50 MB dan katta qilib
# yuklashga ruxsat bermaydi. `file_id` bilan yuborishda chegara yo'q
# (o'lchandi: 332 MB — 0.22 s), ya'ni bu server faqat **birinchi marta**
# qo'lga kiritish uchun kerak. Undan keyin fayl abadiy va bepul tarqaladi.
#
# api_id / api_hash — https://my.telegram.org dan olinadi va `.env` da
# saqlanadi. Ular skriptga faqat shu yerdan uzatiladi, konteyner buyrug'ida
# ko'rinmaydi (`docker inspect` da ham chiqmaydi).
set -euo pipefail

ENV_FILE="${1:-/media/nsn/Shared/Linux/Telegram/tezsaver/.env}"
NAME=tezsaver-botapi
PORT=8082

[ -r "$ENV_FILE" ] || { echo "env fayli o'qilmadi: $ENV_FILE" >&2; exit 1; }
read_env() { grep -m1 "^$1=" "$ENV_FILE" | cut -d= -f2- | tr -d '\r'; }

API_ID="$(read_env TELEGRAM_API_ID)"
API_HASH="$(read_env TELEGRAM_API_HASH)"
[ -n "$API_ID" ] && [ -n "$API_HASH" ] || {
  echo "TELEGRAM_API_ID / TELEGRAM_API_HASH .env da to'ldirilmagan." >&2
  echo "https://my.telegram.org → API development tools" >&2
  exit 1
}

docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d \
  --name "$NAME" \
  --restart unless-stopped \
  -p 127.0.0.1:${PORT}:8081 \
  -e TELEGRAM_API_ID="$API_ID" \
  -e TELEGRAM_API_HASH="$API_HASH" \
  -e TELEGRAM_MAX_WEBHOOK_CONNECTIONS=100 \
  -v tezsaver-botapi-data:/var/lib/telegram-bot-api \
  aiogram/telegram-bot-api:latest >/dev/null

echo "✅ $NAME ishga tushdi → http://localhost:${PORT}"
echo "   .env ga qo'shing:  BOT_API_URL=http://localhost:${PORT}"
