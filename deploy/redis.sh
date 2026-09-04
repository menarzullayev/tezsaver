#!/usr/bin/env bash
# TezSaver uchun Redis konteynerini yaratadi (idempotent).
#
# Uchta talab, uchalasi ham 2026-09-04 deploy'da yo'q edi:
#   --restart unless-stopped   reboot'dan keyin o'zi ko'tariladi
#   nomlangan volume           konteyner qayta yaratilsa ma'lumot qoladi
#                              (anonim volume jimgina yo'qolardi)
#   --appendonly yes           o'chishda oxirgi soniyalar yo'qolmaydi
#                              (gate/sifat tanlash tokenlari Redis'da)
#
# Port 6399: bot db 0, testlar db 15 (TEST_REDIS_URL).
set -euo pipefail

NAME=tezsaver-redis
VOLUME=tezsaver-redis-data

if docker ps -a --format '{{.Names}}' | grep -qx "$NAME"; then
  echo "$NAME allaqachon mavjud — tegilmadi."
  docker inspect "$NAME" --format 'restart={{.HostConfig.RestartPolicy.Name}} volume={{range .Mounts}}{{.Name}}{{end}}'
  exit 0
fi

docker volume create "$VOLUME" >/dev/null
docker run -d \
  --name "$NAME" \
  --restart unless-stopped \
  -p 6399:6379 \
  -v "$VOLUME":/data \
  redis:7-alpine \
  redis-server --appendonly yes --appendfsync everysec >/dev/null

echo "$NAME yaratildi: $(docker exec "$NAME" redis-cli PING)"
