#!/usr/bin/env bash
# 财务中台·可观测性建设：Harbor 判分入口。
# 用法：cd finobs_harbor && docker compose -f env/docker-compose.yml up -d && bash verifier/run.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="${FINOBS_PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x "$ROOT/.venv/bin/python" ]; then
    PY="$ROOT/.venv/bin/python"
  else
    PY="python3"
  fi
fi

if ! "$PY" -c 'import psycopg, prometheus_client, pytest, mutmut' >/dev/null 2>&1; then
  if [ "$PY" = "python3" ]; then
    python3 -m venv "$ROOT/.venv"
    PY="$ROOT/.venv/bin/python"
  fi
  echo "[run.sh] installing verifier dependencies into $ROOT/.venv ..."
  "$PY" -m pip install --quiet -r "$ROOT/verifier/requirements.txt"
fi

export FINOBS_DATABASE_URL="${FINOBS_DATABASE_URL:-postgresql://finobs:finobs@127.0.0.1:55432/finobs}"
export FINOBS_HARBOR_ROOT="$ROOT"

db_ready() {
  "$PY" - <<'PY'
import os
import psycopg

try:
    with psycopg.connect(os.environ["FINOBS_DATABASE_URL"], connect_timeout=2):
        pass
except Exception:
    raise SystemExit(1)
PY
}

if ! db_ready; then
  echo "[run.sh] PostgreSQL not reachable at FINOBS_DATABASE_URL=${FINOBS_DATABASE_URL}"
  if [ "${FINOBS_SKIP_DOCKER:-0}" != "1" ] && command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "[run.sh] starting PostgreSQL 16 via docker compose ..."
    docker compose -f "$ROOT/env/docker-compose.yml" up -d
    ready=0
    for _ in $(seq 1 60); do
      if db_ready; then
        ready=1
        break
      fi
      sleep 2
    done
    if [ "$ready" != "1" ]; then
      echo "FAIL: run.sh: PostgreSQL did not become ready in time" >&2
      exit 1
    fi
  else
    echo "FAIL: run.sh: database unavailable and docker compose not usable" >&2
    exit 1
  fi
fi

echo "[run.sh] python=$PY"
"$PY" -c 'import sys, psycopg, prometheus_client, pytest, mutmut; print("python", sys.version.split()[0], "psycopg", psycopg.__version__, "prometheus_client", prometheus_client.__version__ if hasattr(prometheus_client, "__version__") else "n/a", "pytest", pytest.__version__)'
"$PY" -c 'import importlib.metadata as m; print("mutmut", m.version("mutmut"), "prometheus-client", m.version("prometheus-client"))'

status=0
for check in task_check migration_check solution_check log_check metrics_check negative_check mutation_check; do
  echo ""
  echo "================ ${check} ================"
  if ! "$PY" "$ROOT/verifier/checks/${check}.py"; then
    status=1
  fi
done

echo ""
if [ "$status" -eq 0 ]; then
  echo "ALL CHECKS PASSED"
else
  echo "SOME CHECKS FAILED"
fi
exit "$status"
