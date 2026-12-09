#!/usr/bin/env bash
# Jurnal qatorlarini xabar uchun qisqartiradi (jq shart emas).
#
# stdin: `journalctl -o cat` chiqishi. JSON qator (structlog, LOG_FORMAT=json) uchun
# vaqt, daraja, hodisa va xato turi olinadi; boshqa qatorlar o'zgarishsiz o'tadi.
# Natija `alert.sh` da 600 belgigacha kesiladi.
set -euo pipefail

_field() {  # _field <kalit> <qator>: JSON qatordan oddiy (qochirilmagan) qiymatni oladi
  printf '%s' "$2" | sed -n 's/.*"'"$1"'": *"\([^"]*\)".*/\1/p' | head -n 1
}

_error_type() {  # _error_type <qator>: `exception` matnidan oxirgi `XxxError: ...` ni oladi
  printf '%s' "$1" \
    | sed -n 's/.*"exception": *"\(.*\)"[},].*/\1/p' \
    | sed 's/\\n/ /g' \
    | grep -o '[A-Za-z_.]*\(Error\|Exception\)[^\\]*' \
    | tail -n 1 \
    | cut -c1-160 \
    || true
}

summarize_line() {
  local line="$1"
  case "$line" in
    \{*)
      local ts lvl ev err
      ts="$(_field timestamp "$line")"
      lvl="$(_field level "$line")"
      ev="$(_field event "$line")"
      err="$(_error_type "$line")"
      printf '%s %s %s%s\n' "${ts:-?}" "${lvl:-?}" "${ev:-?}" "${err:+ — $err}"
      ;;
    *)
      printf '%s\n' "$line"
      ;;
  esac
}

summarize_stream() {
  local line
  while IFS= read -r line || [ -n "$line" ]; do
    summarize_line "$line"
  done
}

# Faqat to'g'ridan-to'g'ri bajarilganda stdin'ni o'qiydi (alert.sh uni source qiladi).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  summarize_stream
fi
