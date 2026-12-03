#!/usr/bin/env bash
# Согласованный pg_dump: атомарный локальный файл, затем проверенная копия в отдельном S3.
set -Eeuo pipefail
umask 077

KIND="${1:-nightly}"
TAG="${2:-}"
[[ "$KIND" =~ ^(nightly|predeploy|manual|check)$ ]]
[[ -z "$TAG" || "$TAG" =~ ^[A-Za-z0-9-]{1,40}$ ]]
ROOT="$(realpath -e "${VG_OPS_ROOT:-/opt/videograph}")"
ENV_FILE="$ROOT/shared/.env"
APP="${APP_DIR:-$(readlink -f "$ROOT/current")}"
LOCAL_KEEP_DAYS=7
REMOTE_KEEP_DAYS=30
RCLONE_IMAGE=rclone/rclone:1.76.0
TMP=""
trap '[[ -z "$TMP" ]] || rm -f -- "$TMP"' EXIT
log() { echo "[backup $(date -u +%FT%TZ)] $*"; }
# Compose-файл релиза: infra/compose.yaml (с 2026-11-25), у прежних релизов — в корне.
compose_dir() {
  if [[ -f "$1/infra/compose.yaml" ]]; then echo "$1/infra"; else echo "$1"; fi
}
compose() {
  local dir
  dir="$(compose_dir "$APP")"
  docker compose --project-directory "$dir" --env-file "$ENV_FILE" \
    -f "$dir/compose.yaml" "$@"
}
# Разбор .env выполняет Compose: кавычки, # и подстановки не разбираем самодельным парсером.
# Полный вывод с секретами никогда не выводится в журнал и не сохраняется на диск.
env_get() {
  compose config --environment | awk -v key="$1" 'index($0,key "=")==1 {print substr($0,length(key)+2)}'
}
[[ -f "$ENV_FILE" && -d "$APP" ]]
# Compose требует VG_API_IMAGE/VG_WEB_IMAGE даже для config и exec. deploy.sh задаёт их сам,
# а ночной запуск из systemd берёт их из image-digests.json релиза, который сейчас запущен.
if [[ -z "${VG_API_IMAGE:-}" || -z "${VG_WEB_IMAGE:-}" ]]; then
  IMAGES="$(python3 - "$APP" <<'PY'
import json, re, sys
from pathlib import Path

app = Path(sys.argv[1])
path = app / "image-digests.json"
if not path.is_file():
    sys.exit(f"нет {path}: не из чего взять образы для Compose")
data = json.loads(path.read_text())
if re.fullmatch(r"[0-9a-f]{40}", app.name) and data.get("git_sha") != app.name:
    sys.exit("git_sha в image-digests.json не совпадает с релизом")
for key in ("api", "web"):
    value = data.get(key, "")
    if not isinstance(value, str) or not re.fullmatch(rf"ghcr\.io/[a-z0-9_.-]+/videograph/{key}@sha256:[0-9a-f]{{64}}", value):
        sys.exit(f"некорректная ссылка образа {key}")
    print(value)
PY
)"
  VG_API_IMAGE="$(sed -n 1p <<<"$IMAGES")"
  VG_WEB_IMAGE="$(sed -n 2p <<<"$IMAGES")"
  [[ -n "$VG_API_IMAGE" && -n "$VG_WEB_IMAGE" ]]
  export VG_API_IMAGE VG_WEB_IMAGE
fi
LOCAL_ONLY="$(env_get BACKUP_LOCAL_ONLY)"
if [[ "$LOCAL_ONLY" != true ]]; then
  for name in BACKUP_S3_ENDPOINT BACKUP_S3_BUCKET BACKUP_S3_ACCESS_KEY BACKUP_S3_SECRET_KEY; do
    [[ -n "$(env_get "$name")" ]] || { log "Не задан $name; внешняя резервная копия обязательна"; exit 1; }
  done
fi
BUCKET="$(env_get BACKUP_S3_BUCKET)"
BACKUP_ENDPOINT="$(env_get BACKUP_S3_ENDPOINT)"
[[ "$KIND" != check ]] || { log "Настройки резервирования заданы; доступность S3 проверяется записью дампа"; exit 0; }
mkdir -p "$ROOT/backups"
exec 8>"$ROOT/shared/backup.lock"
flock -n 8 || { log "другое резервирование уже выполняется"; exit 1; }
STEM="$KIND-$(date -u +%Y%m%dT%H%M%SZ)${TAG:+-$TAG}"
TMP="$(mktemp "$ROOT/backups/.$STEM.XXXXXX.partial")"
FILE="$ROOT/backups/$STEM-$$.sql.gz"
compose exec -T postgres pg_dump -U videograph --clean --if-exists videograph | gzip > "$TMP"
gzip -t "$TMP"
mv -- "$TMP" "$FILE"
TMP=""
log "Локальный дамп завершён: $(basename "$FILE")"
if [[ "$LOCAL_ONLY" == true ]]; then
  log "Явно включён BACKUP_LOCAL_ONLY=true: внешняя копия НЕ создана"
else
  # Ключи S3 передаются через окружение процесса docker (-e ИМЯ без значения),
  # поэтому не видны в argv (ps, /proc/*/cmdline). Администратор Docker всё равно
  # видит окружение контейнера: от root/группы docker это не защищает.
  RCLONE_CONFIG_BK_ENDPOINT="$BACKUP_ENDPOINT"
  RCLONE_CONFIG_BK_ACCESS_KEY_ID="$(env_get BACKUP_S3_ACCESS_KEY)"
  RCLONE_CONFIG_BK_SECRET_ACCESS_KEY="$(env_get BACKUP_S3_SECRET_KEY)"
  export RCLONE_CONFIG_BK_ENDPOINT RCLONE_CONFIG_BK_ACCESS_KEY_ID RCLONE_CONFIG_BK_SECRET_ACCESS_KEY
  rclone() {
    docker run --rm -v "$ROOT/backups:/backups:ro" \
      -e RCLONE_CONFIG_BK_TYPE=s3 -e RCLONE_CONFIG_BK_PROVIDER=Other \
      -e RCLONE_CONFIG_BK_ENDPOINT \
      -e RCLONE_CONFIG_BK_ACCESS_KEY_ID \
      -e RCLONE_CONFIG_BK_SECRET_ACCESS_KEY \
      -e RCLONE_S3_NO_CHECK_BUCKET=true "$RCLONE_IMAGE" "$@"
  }
  REMOTE="bk:$BUCKET/postgres/$(basename "$FILE")"
  rclone copyto "/backups/$(basename "$FILE")" "$REMOTE"
  LOCAL_HASH="$(sha256sum "$FILE" | cut -d ' ' -f 1)"
  REMOTE_HASH="$(rclone cat "$REMOTE" | sha256sum | cut -d ' ' -f 1)"
  [[ "$LOCAL_HASH" == "$REMOTE_HASH" ]]
  log "Внешняя копия проверена повторным чтением и SHA-256"
  rclone delete --min-age "${REMOTE_KEEP_DAYS}d" --include '{nightly,predeploy,manual}-*.sql.gz' "bk:$BUCKET/postgres/"
fi
# Только собственные завершённые дампы; .partial не считаются готовыми копиями.
python3 - "$ROOT/backups" "$LOCAL_KEEP_DAYS" <<'CLEANUP'
import re
import sys
import time
from pathlib import Path
root = Path(sys.argv[1])
cutoff = time.time() - int(sys.argv[2]) * 86400
for path in root.iterdir():
    if (not path.is_symlink() and path.is_file()
        and re.fullmatch(r"(?:nightly|predeploy|manual)-[A-Za-z0-9-]+\.sql\.gz", path.name)
        and path.stat().st_mtime < cutoff):
        path.unlink()
CLEANUP
log "Резервирование завершено"
