#!/usr/bin/env bash
# One-shot verifier for the B5 warehouse transfer order task.
#
# Usage:
#   bash verifier/verify.sh                  # full run (HTTP + functional + regression)
#   bash verifier/verify.sh --http-only      # only HTTP contract assertions
#   bash verifier/verify.sh --functional-only
#   bash verifier/verify.sh --regression-only
#   bash verifier/verify.sh --no-frontend-build
#
# Environment overrides:
#   BACKEND_DIR   default: ../reference-solution/backend-src
#   FRONTEND_DIR  default: ../reference-solution/frontend-src
#   PORT          default: 18181
#   MVN_CMD       default: mvn if installed, else <BACKEND_DIR>/mvnw
#   MVN_ARGS      extra Maven args (e.g. -Dmaven.repo.local=/tmp/m2repo)
#   REBUILD_BACKEND=0  reuse an existing target jar
#   OFFLINE=1     use offline-repo/m2 (Maven) and offline-repo/npm-cache (npm) if present
#
# Every suite runs against a freshly started backend (H2 in-memory DB => seed data only).

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

BACKEND_DIR="${BACKEND_DIR:-$ROOT_DIR/reference-solution/backend-src}"
FRONTEND_DIR="${FRONTEND_DIR:-$ROOT_DIR/reference-solution/frontend-src}"
PORT="${PORT:-18181}"
MVN_ARGS="${MVN_ARGS:-}"
REBUILD_BACKEND="${REBUILD_BACKEND:-1}"
SKIP_FRONTEND_BUILD="${SKIP_FRONTEND_BUILD:-0}"
OFFLINE="${OFFLINE:-0}"
JAR="$BACKEND_DIR/target/warehouse-transfer-backend-1.0.0.jar"
BASE_URL="http://127.0.0.1:$PORT"
OFFLINE_REPO="$ROOT_DIR/offline-repo"

RUN_HTTP=1
RUN_FUNCTIONAL=1
RUN_REGRESSION=1

for arg in "$@"; do
  case "$arg" in
    --http-only) RUN_HTTP=1; RUN_FUNCTIONAL=0; RUN_REGRESSION=0 ;;
    --functional-only) RUN_HTTP=0; RUN_FUNCTIONAL=1; RUN_REGRESSION=0 ;;
    --regression-only) RUN_HTTP=0; RUN_FUNCTIONAL=0; RUN_REGRESSION=1 ;;
    --no-frontend-build) SKIP_FRONTEND_BUILD=1 ;;
    --help|-h)
      sed -n '1,22p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

# Optional offline caches (populate with scripts/prepare-offline.sh while online)
NPM_CACHE_ARGS=""
if [ -d "$OFFLINE_REPO/m2" ]; then
  MVN_ARGS="$MVN_ARGS -Dmaven.repo.local=$OFFLINE_REPO/m2"
  [ "$OFFLINE" = "1" ] && MVN_ARGS="$MVN_ARGS -o"
fi
if [ -d "$OFFLINE_REPO/npm-cache" ]; then
  NPM_CACHE_ARGS="--cache $OFFLINE_REPO/npm-cache"
  [ "$OFFLINE" = "1" ] && NPM_CACHE_ARGS="$NPM_CACHE_ARGS --offline"
fi

LOG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/b5-verify.XXXXXX")"
BACKEND_PID=""

if [ -z "${MVN_CMD:-}" ]; then
  if command -v mvn >/dev/null 2>&1; then
    MVN_CMD="mvn"
  elif [ -x "$BACKEND_DIR/mvnw" ]; then
    MVN_CMD="$BACKEND_DIR/mvnw"
  else
    echo "Maven not found (mvn not on PATH and $BACKEND_DIR/mvnw missing)" >&2
    exit 1
  fi
fi

stop_backend() {
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
  BACKEND_PID=""
}
trap stop_backend EXIT

ensure_port_free() {
  if (echo >/dev/tcp/127.0.0.1/"$PORT") >/dev/null 2>&1; then
    echo "Port $PORT is already in use. Set PORT=<free port> and retry." >&2
    return 1
  fi
  return 0
}

start_backend() {
  local log="$1"
  ensure_port_free || return 1
  SERVER_PORT="$PORT" java -jar "$JAR" >"$log" 2>&1 &
  BACKEND_PID=$!
  local i
  for i in $(seq 1 120); do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
      echo "Backend exited before becoming ready. Log tail:" >&2
      tail -40 "$log" >&2
      BACKEND_PID=""
      return 1
    fi
    if curl -sf "$BASE_URL/api/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.25
  done
  echo "Backend did not become ready in time. Log tail:" >&2
  tail -40 "$log" >&2
  stop_backend
  return 1
}

# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
if [ "$REBUILD_BACKEND" = "1" ] || [ ! -f "$JAR" ]; then
  echo "==> Building backend: $BACKEND_DIR"
  ( cd "$BACKEND_DIR" && "$MVN_CMD" -q -DskipTests $MVN_ARGS package ) || {
    echo "Backend build failed" >&2
    exit 1
  }
fi
if [ ! -f "$JAR" ]; then
  echo "Backend jar not found: $JAR" >&2
  exit 1
fi

NEEDS_FRONTEND=0
if [ "$RUN_FUNCTIONAL" = "1" ] || [ "$RUN_REGRESSION" = "1" ]; then
  NEEDS_FRONTEND=1
fi

if [ "$NEEDS_FRONTEND" = "1" ] && [ "$SKIP_FRONTEND_BUILD" != "1" ]; then
  echo "==> Building frontend: $FRONTEND_DIR"
  ( cd "$FRONTEND_DIR" && { [ -d node_modules ] || npm install --no-audit --no-fund $NPM_CACHE_ARGS; } && npm run build ) || {
    echo "Frontend build failed" >&2
    exit 1
  }
fi

if [ "$NEEDS_FRONTEND" = "1" ] && [ ! -d "$SCRIPT_DIR/node_modules" ]; then
  echo "==> Installing verifier dependencies"
  ( cd "$SCRIPT_DIR" && npm install --no-audit --no-fund $NPM_CACHE_ARGS ) || {
    echo "Verifier npm install failed" >&2
    exit 1
  }
fi

# ---------------------------------------------------------------------------
# Suites (each with a fresh backend / fresh H2 seed)
# ---------------------------------------------------------------------------
FAILED=0
RESULTS=""

run_http() {
  echo ""
  echo "==> [HTTP] Contract assertions (fresh DB)"
  start_backend "$LOG_DIR/http-backend.log" || return 1
  node "$SCRIPT_DIR/run_assertions.mjs" --file "$SCRIPT_DIR/assertions.http" --base "$BASE_URL"
  local rc=$?
  stop_backend
  return $rc
}

run_functional() {
  echo ""
  echo "==> [FUNCTIONAL] Frontend functional tests (fresh DB)"
  start_backend "$LOG_DIR/functional-backend.log" || return 1
  ( cd "$SCRIPT_DIR" && API_BASE_URL="$BASE_URL" FRONTEND_DIR="$FRONTEND_DIR" \
      npx vitest run functional.spec.js --reporter=verbose )
  local rc=$?
  stop_backend
  return $rc
}

run_regression() {
  echo ""
  echo "==> [REGRESSION] Regression & performance tests (fresh DB)"
  start_backend "$LOG_DIR/regression-backend.log" || return 1
  ( cd "$SCRIPT_DIR" && API_BASE_URL="$BASE_URL" FRONTEND_DIR="$FRONTEND_DIR" \
      npx vitest run regression.spec.js --reporter=verbose )
  local rc=$?
  stop_backend
  return $rc
}

echo ""
echo "==> [PACKAGE] Deliverable structure, config carrier & licence scan"
if node "$SCRIPT_DIR/package_check.mjs"; then RESULTS="$RESULTS\n  Package checks       PASS"; else RESULTS="$RESULTS\n  Package checks       FAIL"; FAILED=1; fi

if [ "$RUN_HTTP" = "1" ]; then
  if run_http; then RESULTS="$RESULTS\n  HTTP assertions      PASS"; else RESULTS="$RESULTS\n  HTTP assertions      FAIL"; FAILED=1; fi
fi
if [ "$RUN_FUNCTIONAL" = "1" ]; then
  if run_functional; then RESULTS="$RESULTS\n  Functional tests     PASS"; else RESULTS="$RESULTS\n  Functional tests     FAIL"; FAILED=1; fi
fi
if [ "$RUN_REGRESSION" = "1" ]; then
  if run_regression; then RESULTS="$RESULTS\n  Regression/perf      PASS"; else RESULTS="$RESULTS\n  Regression/perf      FAIL"; FAILED=1; fi
fi

echo ""
echo "==================== verifier summary ===================="
printf "%b\n" "$RESULTS"
echo "Backend logs: $LOG_DIR"
echo "=========================================================="

if [ "$FAILED" = "0" ]; then
  echo "All verifier checks passed"
  exit 0
else
  echo "Verifier checks FAILED"
  exit 1
fi
