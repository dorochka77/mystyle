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
