#!/usr/bin/env bash
# Только ручной деплой проверенного SHA из main. Образы скачиваются из GHCR
# по зафиксированным digest; сборки на сервере нет. Миграции требуют окна обслуживания.
# Обычная выкладка из Actions передаёт уже выполненную изолированную авторизацию
# (DOCKER_CONFIG и VG_GHCR_EXISTING_LOGIN=1). Постоянный PAT из .env нужен только
# если скрипт запускают на сервере вручную.
set -Eeuo pipefail
umask 077

SHA="${1:?нужен sha релиза}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "invalid release SHA" >&2; exit 1; }
ROOT="${VG_OPS_ROOT:-/opt/videograph}"
ROOT="$(realpath -e "$ROOT")"
REL="$ROOT/releases/$SHA"
ENV_FILE="$ROOT/shared/.env"
DIGEST_FILE="$REL/image-digests.json"
# Бэкап текущего релиза делает backup.sh рядом с этим скриптом, а не из целевого релиза:
# при откате на релиз до переноса Compose его старый backup.sh не знает infra/compose.yaml.
# Откат запускают скриптом текущего релиза: bash $ROOT/current/infra/deploy/deploy.sh <sha>.
BACKUP_HELPER="$(dirname "$(realpath -e "${BASH_SOURCE[0]}")")/backup.sh"
IMAGE_PREFIX="ghcr.io/dorochka77/videograph"
PHASE=preflight
REGISTRY_CONFIG=""
log() { echo "[deploy $(date -u +%FT%TZ)] $*"; }

# Подставляет VG_API_IMAGE и VG_WEB_IMAGE в Compose, не передавая их в .env приложения.
# Compose-файл релиза: infra/compose.yaml (с 2026-11-25), у прежних релизов — в корне.
compose_dir() {
  if [[ -f "$1/infra/compose.yaml" ]]; then echo "$1/infra"; else echo "$1"; fi
}
compose() {
  local dir
  dir="$(compose_dir "$1")"
  docker compose --project-directory "$dir" --env-file "$ENV_FILE" \
    -f "$dir/compose.yaml" "${@:2}"
}

cleanup_registry_login() {
  local dir="${REGISTRY_CONFIG:-}"
  REGISTRY_CONFIG=""
  if [[ -n "$dir" && -d "$dir" ]]; then
    docker --config "$dir" logout ghcr.io >/dev/null 2>&1 || true
    rm -f "$dir/token"
    rm -rf "$dir"
  fi
  if [[ -n "${DOCKER_CONFIG:-}" && -n "$dir" && "$DOCKER_CONFIG" == "$dir" ]]; then
    unset DOCKER_CONFIG
  fi
}

failed() {
  local rc=$?
  trap - ERR
  log "ОШИБКА: этап $PHASE, релиз $SHA. Автоматического отката схемы/данных нет."
  if [[ "$PHASE" != preflight ]]; then
    compose "$REL" stop caddy web api scheduler worker || true
    log "Приём заказов остановлен. PostgreSQL, Redis и резервные копии сохранены."
  fi
  printf 'failed %s %s\n' "$PHASE" "$SHA" > "$ROOT/shared/deploy-state"
  exit "$rc"
}
trap failed ERR

read_digests() {
  python3 - "$DIGEST_FILE" "$SHA" "$IMAGE_PREFIX" <<'PY'
import json, re, sys
from pathlib import Path

path, sha, prefix = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
if not path.is_file():
    sys.stderr.write(f"нет {path}: нужен image-digests.json из публикации CI для этого SHA\n")
    sys.exit(2)
data = json.loads(path.read_text())
if data.get("git_sha") != sha:
    sys.stderr.write("git_sha в image-digests.json не совпадает с SHA релиза\n")
    sys.exit(2)
pattern = re.compile(rf"^{re.escape(prefix)}/(api|web)@sha256:[0-9a-f]{{64}}$")
for key in ("api", "web"):
    value = data.get(key, "")
    if not isinstance(value, str) or not pattern.fullmatch(value):
        sys.stderr.write(f"некорректная ссылка образа {key}\n")
        sys.exit(2)
    if not value.startswith(f"{prefix}/{key}@"):
        sys.stderr.write(f"образ {key} должен быть {prefix}/{key}@sha256:...\n")
        sys.exit(2)
print(data["api"])
print(data["web"])
PY
}

login_ghcr() {
  local dir user rc
  if [[ "${VG_GHCR_EXISTING_LOGIN:-}" == 1 ]]; then
    if [[ -z "${DOCKER_CONFIG:-}" || ! -d "$DOCKER_CONFIG" ]]; then
      echo "VG_GHCR_EXISTING_LOGIN=1 требует существующий каталог DOCKER_CONFIG" >&2
      return 2
    fi
    return 0
  fi
  dir="$(mktemp -d "${TMPDIR:-/tmp}/videograph-ghcr-XXXXXX")"
  chmod 700 "$dir"
  REGISTRY_CONFIG="$dir"
  export DOCKER_CONFIG="$dir"
  trap 'cleanup_registry_login' EXIT
  if ! user="$(python3 - "$ENV_FILE" "$dir/token" <<'PY'
import sys
from pathlib import Path

env_path, token_path = Path(sys.argv[1]), Path(sys.argv[2])
values = {}
for raw in env_path.read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    if key in {"GHCR_USERNAME", "GHCR_TOKEN"}:
        values[key] = value
user = values.get("GHCR_USERNAME", "").strip()
token = values.get("GHCR_TOKEN", "").strip()
if not user or not token:
    sys.stderr.write("для ручной выкладки нужны непустые GHCR_USERNAME и GHCR_TOKEN в shared/.env\n")
    sys.exit(2)
token_path.write_text(token)
token_path.chmod(0o600)
print(user)
PY
  )"; then
    return 2
  fi
  docker --config "$dir" login ghcr.io --username "$user" --password-stdin <"$dir/token"
  rc=$?
  rm -f "$dir/token"
  return "$rc"
}

[[ -d "$REL" && ! -L "$REL" && -f "$ENV_FILE" ]]
exec 9>"$ROOT/shared/deploy.lock"
flock -n 9 || { log "другая выкатка уже выполняется"; exit 1; }
PREV=""
if [[ -L "$ROOT/current" || -e "$ROOT/current" ]]; then
  PREV="$(readlink -f "$ROOT/current")"
  [[ "$PREV" == "$ROOT/releases/"* && -d "$PREV" ]]
fi

# Старые образы приложения: оставляем 3 последних сборки api и web (их можно снова скачать из GHCR),
# образы работающих контейнеров не трогаем. Ошибки очистки выкатку не останавливают.
prune_old_images() {
  local keep=3 used repo id
  used="$(docker ps -a --format '{{.Image}}' | xargs -r docker image inspect --format '{{.Id}}' 2>/dev/null | sort -u || true)"
  for repo in "${VG_API_IMAGE%@*}" "${VG_WEB_IMAGE%@*}"; do
    docker images --no-trunc --format '{{.ID}}' "$repo" 2>/dev/null | awk '!seen[$0]++' | tail -n +$((keep + 1)) |
      while read -r id; do
        if ! grep -qxF "$id" <<<"$used"; then docker rmi "$id" >/dev/null 2>&1 || true; fi
      done || true
  done
  log "Старые образы почищены, свободно: $(df -h / | awk 'NR==2{print $4}')"
}

mapfile -t IMAGES < <(read_digests)
export VG_API_IMAGE="${IMAGES[0]}"
export VG_WEB_IMAGE="${IMAGES[1]}"
compose "$REL" config --quiet
log "Вход в GHCR и загрузка образов по digest до остановки текущего приложения"
login_ghcr
prune_old_images
compose "$REL" pull
compose "$REL" run --rm --no-deps api python -c 'from app.infrastructure.config import get_settings; get_settings(); print("settings valid")'
if [[ -n "$PREV" ]]; then
  APP_DIR="$PREV" bash "$BACKUP_HELPER" check
  PHASE=maintenance
  printf 'maintenance %s\n' "$SHA" > "$ROOT/shared/deploy-state"
  compose "$PREV" stop scheduler
  compose "$PREV" stop caddy web api
  compose "$PREV" stop worker
  APP_DIR="$PREV" bash "$BACKUP_HELPER" predeploy "${SHA:0:7}"
fi
PHASE=migration-and-start
printf 'starting %s\n' "$SHA" > "$ROOT/shared/deploy-state"
# Старые worker/API уже остановлены; несовместимая миграция не выполняется под ними.
REL_COMPOSE="$(compose_dir "$REL")"
timeout 300 docker compose --project-directory "$REL_COMPOSE" --env-file "$ENV_FILE" \
  -f "$REL_COMPOSE/compose.yaml" up -d --no-build --pull never --wait --wait-timeout 180 --remove-orphans
PHASE=readiness
compose "$REL" exec -T api python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/api/health/ready", timeout=5)'
compose "$REL" exec -T web node -e 'fetch("http://127.0.0.1:3000/").then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))'
curl --fail --silent --show-error --max-time 10 --output /dev/null -H "Host: myfacevideo.ru" http://127.0.0.1/api/health/ready
curl --fail --silent --show-error --max-time 10 --output /dev/null -H "Host: myfacevideo.ru" http://127.0.0.1/
ln -sfn "$REL" "$ROOT/current"
printf 'ready %s\n' "$SHA" > "$ROOT/shared/deploy-state"
prune_old_images
# Каталоги старых релизов не удаляются автоматически: это материал восстановления.
log "Релиз $SHA готов. Предыдущий релиз и бэкапы сохранены."
