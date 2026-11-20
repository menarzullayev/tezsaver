#!/usr/bin/env bash
# TezSaver bazasining kunlik zaxira nusxasi.
#
# systemd `tezsaver-backup.timer` orqali chaqiriladi. Baza paroli faqat
# `.env` dan o'qiladi va `mysqldump` ga vaqtinchalik defaults-fayl orqali
# beriladi — buyruq qatorida bermaymiz, chunki u `ps` da hammaga ko'rinadi.
set -euo pipefail

ENV_FILE="${1:-/media/nsn/Shared/Linux/Telegram/tezsaver/.env}"
DEST_DIR="${2:-/home/nsn/backups/tezsaver}"
KEEP_DAYS="${3:-7}"

[ -r "$ENV_FILE" ] || { echo "env fayli o'qilmadi: $ENV_FILE" >&2; exit 1; }

read_env() { grep -m1 "^$1=" "$ENV_FILE" | cut -d= -f2- | tr -d '\r'; }

# DB_SYNC_URL — SQLAlchemy shaklida. Parolda `@` yoki `:` bo'lishi mumkin,
# shuning uchun uni qo'lda emas, urllib bilan ajratamiz.
DB_URL_RAW="$(read_env DB_SYNC_URL)"
[ -n "$DB_URL_RAW" ] || DB_URL_RAW="$(read_env DB_URL)"
[ -n "$DB_URL_RAW" ] || { echo "DB_SYNC_URL ham, DB_URL ham bo'sh" >&2; exit 1; }

eval "$(
  DB_URL_RAW="$DB_URL_RAW" python3 - <<'PY'
import os
import shlex
from urllib.parse import urlsplit, unquote

u = urlsplit(os.environ["DB_URL_RAW"])
if not u.hostname or not u.path.lstrip("/"):
    raise SystemExit("DB URL to'liq emas")

for name, value in (
    ("DB_HOST", u.hostname),
    ("DB_PORT", str(u.port or 3306)),
    ("DB_USER", unquote(u.username or "")),
    ("DB_PASS", unquote(u.password or "")),
    ("DB_NAME", u.path.lstrip("/")),
):
    print(f"{name}={shlex.quote(value)}")
PY
)"

mkdir -p "$DEST_DIR"
chmod 700 "$DEST_DIR"

# Parol faqat shu faylda, 600 huquqda va skript tugashi bilan o'chadi.
CNF="$(mktemp)"
chmod 600 "$CNF"
trap 'rm -f "$CNF"' EXIT

cat > "$CNF" <<EOF
[client]
host=${DB_HOST}
port=${DB_PORT}
user=${DB_USER}
password=${DB_PASS}
EOF

STAMP="$(date '+%Y%m%d-%H%M%S')"
OUT="${DEST_DIR}/tezsaver-${STAMP}.sql.gz"

# --single-transaction: InnoDB'da jadval qulflanmaydi, bot ishlab turaveradi.
# --no-tablespaces: aks holda mysqldump PROCESS huquqini so'raydi va har safar
#   jurnalga "Error: Access denied" yozadi. Bizga tablespace ma'lumoti kerak
#   emas, dump esa usiz ham to'liq.
# Fayl avval `.part` nomi bilan yoziladi — yarim yozilgan dump zaxira sifatida
# ko'rinib qolmasligi uchun.
mysqldump --defaults-extra-file="$CNF" \
  --single-transaction \
  --no-tablespaces \
  --routines --triggers --events \
  --default-character-set=utf8mb4 \
  "$DB_NAME" | gzip -9 > "${OUT}.part"

mv "${OUT}.part" "$OUT"
chmod 600 "$OUT"

# Bo'sh yoki shubhali kichik dump — muvaffaqiyat emas.
SIZE="$(stat -c %s "$OUT")"
if [ "$SIZE" -lt 1024 ]; then
  echo "dump juda kichik (${SIZE} bayt), saqlanmadi: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi

# Hajm yetarli bo'lishi hali zaxira ochilishini bildirmaydi. Ikki tekshiruv:
#
# 1. `gzip -t` — arxiv butunligi (disk to'lib qolgan yoki yozuv yarmida
#    uzilgan bo'lsa shu yerda ko'rinadi).
# 2. `-- Dump completed` — mysqldump bu qatorni ENG OXIRIDA yozadi. U
#    bo'lmasa dump o'rtasida uzilgan: fayl to'g'ri gzip, ichi esa chala.
#
# Buzuq zaxira yo'q zaxiradan yomonroq — u borga o'xshab turadi.
if ! gzip -t "$OUT" 2>/dev/null; then
  echo "zaxira arxivi buzuq, saqlanmadi: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi

if ! zcat "$OUT" | tail -5 | grep -q -- "-- Dump completed"; then
  echo "dump chala (yakuniy qator yo'q), saqlanmadi: $OUT" >&2
  rm -f "$OUT"
  exit 1
fi

find "$DEST_DIR" -name 'tezsaver-*.sql.gz' -type f -mtime "+${KEEP_DAYS}" -delete
find "$DEST_DIR" -name '*.part' -type f -mtime +1 -delete

COUNT="$(find "$DEST_DIR" -name 'tezsaver-*.sql.gz' -type f | wc -l)"
echo "zaxira tayyor: $OUT (${SIZE} bayt, jami ${COUNT} nusxa)"
