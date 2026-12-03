#!/usr/bin/env bash
# Единственная команда проверки устройства: bash verify/run.sh
set -euo pipefail
cd "$(dirname "$0")/.."
failed=0
run() {
  local name=$1; shift
  if "$@"; then echo "ok    $name"; else echo "FAIL  $name"; failed=1; fi
}
py() { uv run --project backend --frozen --quiet python "$@"; }
run tree        py verify/checks/tree.py
run imports     py verify/checks/imports.py
run frontend    py verify/checks/frontend_imports.py
run legacy      py verify/checks/legacy.py
run payments    py verify/checks/payments.py
run selftest    py verify/checks/selftest.py
run openapi     bash -c 'cd backend && uv run --frozen --quiet python openapi_dump.py --check'
exit $failed
