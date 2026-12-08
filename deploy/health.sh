#!/usr/bin/env bash
# Bog'liqliklar tirikmi — jarayondan TASHQARIDA tekshiradi.
#
# `Restart=always` faqat jarayon o'lganini tutadi. MySQL yoki Redis yiqilsa
# bot jarayoni tirik qoladi va systemd "active" ko'rsatadi: Redis uzilishi
# kodda ataylab yumshoq kechiriladi (sozlamalar va kesh usiz ham ishlaydi),
# ya'ni bot jimgina buzilgan holatda ishlab yuraveradi.
#
# Tekshiruv ataylab botning ichida emas: jarayonning o'zi qotib qolsa yoki
# event loop bloklansa, ichkaridagi tekshiruv ham qotardi — eng muhim
# holatda ishlamasdi.
#
# systemd timer orqali chaqiriladi. Xabar `notify.sh` orqali ketadi, ya'ni
# cheklangan: har 15 daqiqada bittadan ko'p emas.
set -uo pipefail

ENV_FILE="${1:-/media/nsn/Shared/Linux/Telegram/tezsaver/.env}"

[ -r "$ENV_FILE" ] || { echo "env fayli o'qilmadi: $ENV_FILE" >&2; exit 1; }

# shellcheck source=deploy/notify.sh
. "$(dirname "$(readlink -f "$0")")/notify.sh"

FAILURES=()

# --- Telegram ---
TOKEN="$(notify_read_env "$ENV_FILE" BOT_TOKEN)"
if [ -z "$TOKEN" ]; then
    FAILURES+=("BOT_TOKEN .env da yo'q")
elif ! curl -fsS -o /dev/null --max-time 15 "https://api.telegram.org/bot${TOKEN}/getMe"; then
    FAILURES+=("Telegram API javob bermadi (getMe)")
fi

# --- MySQL ---
# Baza nomi va foydalanuvchisi `DB_SYNC_URL` dan olinadi, chunki u
# `mysql+asyncmy://user:parol@host:port/baza` ko'rinishida va parsing
# oddiy. Parol o'zgaruvchida qoladi, hech qayerga chiqarilmaydi.
DB_URL="$(notify_read_env "$ENV_FILE" DB_SYNC_URL)"
if [ -z "$DB_URL" ]; then
    FAILURES+=("DB_SYNC_URL .env da yo'q")
else
    CRED="${DB_URL#*://}"; CRED="${CRED%%@*}"
    HOSTPART="${DB_URL##*@}"
    DB_USER="${CRED%%:*}"; DB_PASS="${CRED#*:}"
    DB_NAME="${HOSTPART##*/}"; DB_NAME="${DB_NAME%%\?*}"
    DB_HOST="${HOSTPART%%:*}"
    if ! MYSQL_PWD="$DB_PASS" mysql -h "$DB_HOST" -u "$DB_USER" \
        -e 'SELECT 1' "$DB_NAME" >/dev/null 2>&1; then
        FAILURES+=("MySQL javob bermadi (SELECT 1)")
    fi
fi

# --- Redis ---
REDIS_URL="$(notify_read_env "$ENV_FILE" REDIS_URL)"
if [ -z "$REDIS_URL" ]; then
    FAILURES+=("REDIS_URL .env da yo'q")
else
    REDIS_HOSTPORT="${REDIS_URL#*://}"; REDIS_HOSTPORT="${REDIS_HOSTPORT%%/*}"
    REDIS_HOST="${REDIS_HOSTPORT%%:*}"; REDIS_PORT="${REDIS_HOSTPORT##*:}"
    [ "$REDIS_PORT" = "$REDIS_HOST" ] && REDIS_PORT=6379
    if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping 2>/dev/null | grep -q PONG; then
        FAILURES+=("Redis javob bermadi (PING)")
    fi
fi

# --- Yuklash muvaffaqiyati ---
# Bog'liqliklar tirik bo'lsa ham bot foydasiz bo'lishi mumkin: yt-dlp
# ekstraktori buzilsa yoki platforma qarshi chora ko'rsa, har so'rov
# `failed` bo'lib yozilaveradi va hech kim buni sezmaydi. 2026-09-10 da
# jonli bazada muvaffaqiyat 64% edi va bu faqat qo'lda SQL yozilganda
# ko'rindi.
#
# Oxirgi soat olinadi va kamida 10 ta urinish bo'lishi shart: uchta
# so'rovdan bittasi yiqilsa "33%" chiqadi, bu esa shovqin.
if [ -n "${DB_NAME:-}" ]; then
    RATE="$(MYSQL_PWD="$DB_PASS" mysql -N -h "$DB_HOST" -u "$DB_USER" "$DB_NAME" -e "
        SELECT CASE WHEN COUNT(*) < 10 THEN -1
                    ELSE ROUND(100 * SUM(status='done') / COUNT(*))
               END
        FROM downloads
        WHERE created_at > NOW() - INTERVAL 1 HOUR
          AND status IN ('done','failed');" 2>/dev/null)"
    MIN_RATE=50
    if [ -n "$RATE" ] && [ "$RATE" -ge 0 ] && [ "$RATE" -lt "$MIN_RATE" ]; then
        FAILURES+=("Yuklash muvaffaqiyati ${RATE}% (chegara ${MIN_RATE}%) — oxirgi 1 soat")
    fi

    # Platforma bo'yicha ham: Instagram yiqilsa YouTube uni umumiy foizda
    # "yashiradi" (2026-09-11, 18-qaror). Chegara o'sha — 10 urinish.
    while IFS=$'\t' read -r PLATFORM TOTAL PRATE; do
        [ -n "$PLATFORM" ] || continue
        if [ "$PRATE" -lt "$MIN_RATE" ]; then
            FAILURES+=("${PLATFORM}: muvaffaqiyat ${PRATE}% (${TOTAL} urinish, oxirgi 1 soat)")
        fi
    done < <(MYSQL_PWD="$DB_PASS" mysql -N -B -h "$DB_HOST" -u "$DB_USER" "$DB_NAME" -e "
        SELECT platform, COUNT(*), ROUND(100 * SUM(status='done') / COUNT(*))
        FROM downloads
        WHERE created_at > NOW() - INTERVAL 1 HOUR
          AND status IN ('done','failed')
        GROUP BY platform
        HAVING COUNT(*) >= 10;" 2>/dev/null)
fi

# --- Instagram burner ---
# Instagram avval anonim so'raladi, rad etilsa burner cookie bilan
# (`Extractor._anonymous_first`). Hodisalar soatlik Redis kalitlarida:
# `ig:<hodisa>:<YYYYMMDDHH>` (UTC). Burner rad etilsa yoki cookie'si
# eskirsa story, yosh cheklovi va limit ortidagi hamma narsa JIMGINA
# yopiladi — foydalanuvchi faqat "kirish kerak" ko'radi.
if [ -n "${REDIS_HOST:-}" ]; then
    REDIS_DB="${REDIS_URL##*/}"
    [[ "$REDIS_DB" =~ ^[0-9]+$ ]] || REDIS_DB=0
    ig_events() {  # oxirgi 2 soat yig'indisi
        local total=0 hour value
        for hour in "$(date -u +%Y%m%d%H)" "$(date -u -d '-1 hour' +%Y%m%d%H)"; do
            value="$(redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n "$REDIS_DB" \
                GET "ig:$1:$hour" 2>/dev/null)"
            [[ "$value" =~ ^[0-9]+$ ]] || value=0
            total=$((total + value))
        done
        echo "$total"
    }
    EXPIRED="$(ig_events cookie_expired)"
    REFUSED="$(ig_events burner_refused)"
    if [ "$EXPIRED" -gt 0 ]; then
        FAILURES+=("Instagram burner cookie'si eskirgan (${EXPIRED} marta, 2 soat) — yangi cookie kerak")
    fi
    if [ "$REFUSED" -ge 3 ]; then
        FAILURES+=("Instagram burner ${REFUSED} marta rad etildi (2 soat). Anonim: limit $(ig_events anon_rate_limit), kirish kerak $(ig_events anon_auth)")
    fi
fi

# --- Diskda joy ---
# Bot yuklashni diskka yozadi. Disk to'lsa yuklash ham, MySQL ham yiqiladi,
# lekin jarayon tirik qolaveradi.
FREE_MB="$(df -Pm /media/nsn/Shared/Linux/Telegram/tezsaver | awk 'NR==2 {print $4}')"
if [ "${FREE_MB:-0}" -lt 2000 ]; then
    FAILURES+=("Diskda atigi ${FREE_MB} MB bo'sh joy qoldi")
fi

if [ ${#FAILURES[@]} -eq 0 ]; then
    echo "sog'liq: hammasi joyida"
    exit 0
fi

printf "sog'liq: %s\n" "${FAILURES[@]}" >&2
notify_throttled "$ENV_FILE" "health" "⚠️ TezSaver sog'liq tekshiruvi

Vaqt: $(date '+%Y-%m-%d %H:%M:%S %Z')

$(printf '• %s\n' "${FAILURES[@]}")

Bot jarayoni ishlayotgan bo'lishi mumkin — systemd buni yiqilish deb
hisoblamaydi."
exit 1
