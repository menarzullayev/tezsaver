#!/usr/bin/env bash
# TezSaver ishdan chiqqanda adminlarga xabar beradi.
#
# systemd `OnFailure=` orqali chaqiriladi. Token va admin ID'lari faqat
# `.env` dan o'qiladi — ular systemd unit faylida ham, jurnalda ham
# ko'rinmaydi.
#
# Xabarlar cheklanadi (`notify.sh`), chunki `Restart=always` bilan systemd
# HAR BIR yiqilishda bu skriptni ishga tushiradi.
set -euo pipefail

ENV_FILE="${1:-/media/nsn/Shared/Linux/Telegram/tezsaver/.env}"
UNIT="${2:-tezsaver.service}"

[ -r "$ENV_FILE" ] || { echo "env fayli o'qilmadi: $ENV_FILE" >&2; exit 1; }

# shellcheck source=deploy/notify.sh
. "$(dirname "$(readlink -f "$0")")/notify.sh"
# shellcheck source=deploy/journal_summary.sh
. "$(dirname "$(readlink -f "$0")")/journal_summary.sh"

STATE="$(systemctl show "$UNIT" -p Result --value 2>/dev/null || echo 'unknown')"
WHEN="$(date '+%Y-%m-%d %H:%M:%S %Z')"
# JSON qatorlar qisqartiriladi (vaqt, daraja, hodisa, xato turi); qolganlari o'zgarmaydi.
TAIL="$(journalctl -u "$UNIT" -n 8 --no-pager -o cat 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | summarize_stream | tail -c 600)"

notify_throttled "$ENV_FILE" "$UNIT" "🔴 ${UNIT} ishdan chiqdi

Vaqt: ${WHEN}
Sabab: ${STATE}

Oxirgi jurnal:
${TAIL}"
