# Adminlarga Telegram orqali xabar yuborish — umumiy qism.
#
# `alert.sh` va `health.sh` shu faylni `source` qiladi. Ikkinchi yuboruvchi
# paydo bo'lgach ajratildi: token o'qish va xabar cheklash mantiqini ikki
# joyda saqlash ularning bir-biridan uzoqlashib ketishiga olib borardi.
#
# Bu fayl mustaqil ishga tushirilmaydi, shuning uchun shebang ham,
# `set -euo pipefail` ham yo'q — ularni chaqiruvchi skript o'rnatadi.

# `.env` dan bitta qiymatni o'qiydi. Token va admin ID'lari faqat shu
# yo'l bilan olinadi — ular systemd unit fayliga ham, jurnalga ham
# tushmasligi kerak.
notify_read_env() {
    grep -m1 "^$2=" "$1" | cut -d= -f2- | tr -d '\r'
}

# Xabar yuboradi, lekin oynada faqat bir marta.
#
#   notify_throttled <env-fayli> <stamp-nomi> <matn>
#
# Stamp faylda ikki son: oxirgi yuborilgan vaqt va shundan beri jim
# o'tkazilgan urinishlar soni. Oyna ochilgach ularning soni xabarga
# qo'shiladi — aks holda bitta xabar bir marta yiqilgandek ko'rinardi.
#
# Oyna `ALERT_THROTTLE_SECONDS` bilan o'zgartiriladi (standart 15 daqiqa).
# U kerak, chunki `Restart=always` bilan systemd har yiqilishda
# `OnFailure=` ni ishga tushiradi: 2026-09-09 da o'lchandi — 72 soniyada
# 8 ta xabar, ya'ni soatiga ~400 ta, va bu hech qachon to'xtamaydi.
notify_throttled() {
    local env_file="$1" stamp_name="$2" text="$3"
    local throttle="${ALERT_THROTTLE_SECONDS:-900}"
    local stamp="${TMPDIR:-/tmp}/tezsaver-alert-${stamp_name}.stamp"
    local now last=0 skipped=0

    now="$(date +%s)"
    if [ -r "$stamp" ]; then
        read -r last skipped < "$stamp" || true
        last="${last:-0}"
        skipped="${skipped:-0}"
    fi

    if [ "$((now - last))" -lt "$throttle" ]; then
        printf '%s %s\n' "$last" "$((skipped + 1))" > "$stamp"
        echo "xabar cheklandi: oxirgisidan $((now - last))s o'tdi (chegara ${throttle}s)" >&2
        return 0
    fi

    if [ "$skipped" -gt 0 ]; then
        text="${text}

Bundan oldin yana ${skipped} marta takrorlangan (xabar cheklangan edi)."
    fi

    local token admins
    token="$(notify_read_env "$env_file" BOT_TOKEN)"
    admins="$(notify_read_env "$env_file" BOOTSTRAP_ADMIN_IDS | tr -d '[] ')"
    [ -n "$token" ] || { echo "BOT_TOKEN bo'sh" >&2; return 1; }
    [ -n "$admins" ] || { echo "BOOTSTRAP_ADMIN_IDS bo'sh" >&2; return 1; }

    local id
    for id in ${admins//,/ }; do
        curl -fsS -o /dev/null --max-time 15 \
            --data-urlencode "chat_id=${id}" \
            --data-urlencode "text=${text}" \
            "https://api.telegram.org/bot${token}/sendMessage" \
            || echo "xabar yuborilmadi: ${id}" >&2
    done

    printf '%s 0\n' "$now" > "$stamp"
}
