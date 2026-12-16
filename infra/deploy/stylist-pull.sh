#!/usr/bin/env bash
# Выкатка My Face Style с готовых образов из GHCR (их собирает GitHub Actions).
# Запуск: printf '%s' "$TOKEN" | bash stylist-pull.sh <образ api> <образ web>
# Токен приходит в stdin и живёт только во временном конфиге docker.
set -euo pipefail
api=$1
web=$2
cfg=$(mktemp -d)
trap 'rm -rf "$cfg"' EXIT
DOCKER_CONFIG=$cfg docker login ghcr.io -u dorochka77 --password-stdin
DOCKER_CONFIG=$cfg docker pull -q "$api"
DOCKER_CONFIG=$cfg docker pull -q "$web"
# Локальные имена из compose: ручной «up -d» на сервере берёт ту же версию.
docker tag "$api" stylist-api
docker tag "$web" stylist-web
cd /opt/stylist/src
docker compose -p stylist -f infra/compose.stylist.yaml --env-file /opt/stylist/.env up -d --no-build
docker image prune -f >/dev/null
# Старые образы с тегами копятся (по 1-2 ГБ): оставляем 3 последних каждого вида
# и всё, что используют контейнеры. Снимаем только тег; слой удаляется, если он больше никому не нужен.
used=$(docker ps -aq | xargs -r docker inspect --format '{{.Image}}' | sort -u)
for repo in ghcr.io/dorochka77/mystyle-api ghcr.io/dorochka77/mystyle-web; do
  docker image ls "$repo" --format '{{.Repository}}:{{.Tag}} {{.ID}}' | awk 'NR>3' |
    while read -r ref id; do
      full=$(docker image inspect --format '{{.Id}}' "$id" 2>/dev/null || true)
      if [ -n "$full" ] && grep -qxF "$full" <<<"$used"; then continue; fi
      docker image rm "$ref" >/dev/null 2>&1 || true
    done
done
docker image prune -f >/dev/null
