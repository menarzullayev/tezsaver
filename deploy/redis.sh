#!/usr/bin/env bash
# TezSaver uchun Redis konteynerini yaratadi (idempotent).
#
# Uchta talab, uchalasi ham 2026-09-04 deploy'da yo'q edi:
#   --restart unless-stopped   reboot'dan keyin o'zi ko'tariladi
#   nomlangan volume           konteyner qayta yaratilsa ma'lumot qoladi
#                              (anonim volume jimgina yo'qolardi)
#   --appendonly yes           o'chishda oxirgi soniyalar yo'qolmaydi
#                              (gate/sifat tanlash tokenlari Redis'da)
#   --maxmemory                chegara YO'Q edi: Redis RAM tugaguncha
#                              o'sardi va OOM-killer uni o'ldirardi.
#                              2026-09-10 miqyos o'lchovi: 10M
#                              foydalanuvchida kalitlar ~4 GB
#                              (`limit:daily` 982 MB, `ads:sent_week`
#                              982 MB va hokazo) — miqyos.md.
#   volatile-lru               `allkeys-lru` EMAS: `gate:shown`,
#                              `gate:passed`, `cache:hits`,
#                              `cache:misses` da TTL yo'q va ular admin
#                              paneli hisoblagichlari. `volatile-lru`
#                              faqat muddatli kalitlarni (kesh, limit,
#                              gate a'zoligi) siqib chiqaradi.
#
# Port 6399: bot db 0, testlar db 15 (TEST_REDIS_URL).
set -euo pipefail

NAME=tezsaver-redis
VOLUME=tezsaver-redis-data

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
  echo "$NAME allaqachon mavjud — tegilmadi."
  docker inspect "$NAME" --format 'restart={{.HostConfig.RestartPolicy.Name}} volume={{range .Mounts}}{{.Name}}{{end}}'
  # Eski konteynerda `maxmemory` bo'lmasligi mumkin. `CONFIG SET` uni
  # darhol qo'yadi, lekin konteyner qayta yaratilganda yo'qoladi —
  # shuning uchun ogohlantiramiz.
  if [ "$(docker exec "$NAME" redis-cli CONFIG GET maxmemory | tail -1)" = "0" ]; then
    docker exec "$NAME" redis-cli CONFIG SET maxmemory "${REDIS_MAXMEMORY:-2gb}" >/dev/null
    docker exec "$NAME" redis-cli CONFIG SET maxmemory-policy volatile-lru >/dev/null
    echo "  maxmemory qo'yildi (vaqtincha). Doimiy bo'lishi uchun konteynerni"
    echo "  qayta yarating: docker rm -f $NAME && deploy/redis.sh"
  fi
  exit 0
fi

docker volume create "$VOLUME" >/dev/null
docker run -d \
  --name "$NAME" \
  --restart unless-stopped \
  -p 6399:6379 \
  -v "$VOLUME":/data \
  redis:7-alpine \
  redis-server --appendonly yes --appendfsync everysec \
    --maxmemory "${REDIS_MAXMEMORY:-2gb}" --maxmemory-policy volatile-lru >/dev/null

echo "$NAME yaratildi: $(docker exec "$NAME" redis-cli PING)"
