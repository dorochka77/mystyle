#!/usr/bin/env bash
# Ставит или обновляет ночной таймер бэкапа из текущего релиза. Запуск от root.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
install -m 644 "$SRC/videograph-backup.service" /etc/systemd/system/videograph-backup.service
install -m 644 "$SRC/videograph-backup.timer" /etc/systemd/system/videograph-backup.timer
systemctl daemon-reload
systemctl enable --now videograph-backup.timer
systemctl list-timers videograph-backup.timer --no-pager
