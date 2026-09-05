#!/usr/bin/env bash
# TezSaver ishdan chiqqanda adminlarga xabar beradi.
#
# systemd `OnFailure=` orqali chaqiriladi. Token va admin ID'lari faqat
# `.env` dan o'qiladi — ular systemd unit faylida ham, jurnalda ham
# ko'rinmaydi.
set -euo pipefail

ENV_FILE="${1:-/home/nsn/Telegram/tezsaver/.env}"
UNIT="${2:-tezsaver.service}"

[ -r "$ENV_FILE" ] || { echo "env fayli o'qilmadi: $ENV_FILE" >&2; exit 1; }

read_env() { grep -m1 "^$1=" "$ENV_FILE" | cut -d= -f2- | tr -d '\r'; }

TOKEN="$(read_env BOT_TOKEN)"
ADMINS="$(read_env BOOTSTRAP_ADMIN_IDS | tr -d '[] ')"
[ -n "$TOKEN" ] || { echo "BOT_TOKEN bo'sh" >&2; exit 1; }
[ -n "$ADMINS" ] || { echo "BOOTSTRAP_ADMIN_IDS bo'sh" >&2; exit 1; }

STATE="$(systemctl show "$UNIT" -p Result --value 2>/dev/null || echo 'unknown')"
WHEN="$(date '+%Y-%m-%d %H:%M:%S %Z')"
TAIL="$(journalctl -u "$UNIT" -n 8 --no-pager -o cat 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | tail -c 600)"

TEXT="🔴 ${UNIT} ishdan chiqdi

Vaqt: ${WHEN}
Sabab: ${STATE}

Oxirgi jurnal:
${TAIL}"

for ID in ${ADMINS//,/ }; do
  curl -fsS -o /dev/null --max-time 15 \
    --data-urlencode "chat_id=${ID}" \
    --data-urlencode "text=${TEXT}" \
    "https://api.telegram.org/bot${TOKEN}/sendMessage" \
    || echo "xabar yuborilmadi: ${ID}" >&2
done
