#!/usr/bin/env bash
# Independent verifier for the SvelteKit product catalog performance task.
# Usage:
#   cd workspace && bash ../verifier/verify.sh
#   cd reference && bash ../verifier/verify.sh
#   bash verifier/verify.sh reference        # from repository root
#   bash verifier/verify.sh workspace
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

PORT="${VERIFIER_PORT:-4391}"
HOST="${VERIFIER_HOST:-127.0.0.1}"
BASE_URL="http://${HOST}:${PORT}"
THRESHOLD="${VERIFIER_P95_MS:-200}"
ROUNDS="${PERF_ROUNDS:-5}"
REQUESTS="${PERF_REQUESTS:-100}"
SEED="${VERIFIER_SEED:-90210}"
PRODUCTS="${VERIFIER_PRODUCTS:-200}"
ORDERS="${VERIFIER_ORDERS:-500}"
ITEMS_PER_ORDER="${VERIFIER_ITEMS_PER_ORDER:-50}"

TARGET_ARG="${1:-${VERIFIER_TARGET:-}}"
if [ -n "$TARGET_ARG" ]; then
  if ! TARGET_DIR="$(cd "$TARGET_ARG" 2>/dev/null && pwd)"; then
    echo "target directory not found: $TARGET_ARG" >&2
    exit 2
  fi
elif [ -f "$PWD/package.json" ] && [ -f "$PWD/scripts/migrate.mjs" ]; then
  TARGET_DIR="$PWD"
elif [ -f "$ROOT_DIR/reference/package.json" ]; then
  TARGET_DIR="$ROOT_DIR/reference"
elif [ -f "$ROOT_DIR/workspace/package.json" ]; then
  TARGET_DIR="$ROOT_DIR/workspace"
else
  echo "cannot locate a workspace/ or reference/ project; pass a path" >&2
  exit 2
fi

TMP_DIR="$(mktemp -d)"
SERVER_PID=""
cleanup() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null
    wait "$SERVER_PID" 2>/dev/null
  fi
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

PASSED=0
FAILED=0
pass_check() {
  PASSED=$((PASSED + 1))
  echo "[PASS] $1: $2"
}
fail_check() {
  FAILED=$((FAILED + 1))
  echo "[FAIL] $1: $2"
}

ADAPTER="$TARGET_DIR/src/lib/db/adapter.mjs"
MIG_PROBE="$SCRIPT_DIR/lib/mig_probe.mjs"
HTTP_CHECKS="$SCRIPT_DIR/lib/http_checks.mjs"

# 输出仓库相对路径（避免把构建机绝对路径带进交付证据）
case "$TARGET_DIR" in
  "$ROOT_DIR"/*) TARGET_LABEL="${TARGET_DIR#"$ROOT_DIR"/}" ;;
  *) TARGET_LABEL="$(basename "$TARGET_DIR")" ;;
esac
echo "[INFO] verifier target=$TARGET_LABEL port=$PORT threshold=${THRESHOLD}ms rounds=$ROUNDS requests=$REQUESTS seed=$SEED"

if [ ! -d "$TARGET_DIR/node_modules" ]; then
  echo "[INFO] node_modules missing; running npm install"
  if ! (cd "$TARGET_DIR" && npm install --no-audit --no-fund >"$TMP_DIR/npm-install.log" 2>&1); then
    echo "[FAIL] dependency_install: npm install failed" >&2
    tail -20 "$TMP_DIR/npm-install.log" >&2
    exit 1
  fi
fi

if [ "${VERIFIER_SKIP_BUILD:-0}" != "1" ]; then
  echo "[INFO] building target"
  if ! (cd "$TARGET_DIR" && npm run build >"$TMP_DIR/build.log" 2>&1); then
    echo "[FAIL] build: npm run build failed" >&2
    tail -30 "$TMP_DIR/build.log" >&2
    exit 1
  fi
  echo "[INFO] build OK"
elif [ ! -d "$TARGET_DIR/build" ]; then
  echo "[FAIL] build: VERIFIER_SKIP_BUILD=1 but build/ is missing" >&2
  exit 1
fi

# --- Check 1: migrations up from an empty database ---
DB_UP="$TMP_DIR/mig_up.db"
detail=""
if (cd "$TARGET_DIR" && node scripts/migrate.mjs up --db "$DB_UP" >"$TMP_DIR/check1.log" 2>&1) &&
  detail="$(node "$MIG_PROBE" --adapter "$ADAPTER" --db "$DB_UP" --command ready --tables products,orders,order_items 2>&1)"; then
  pass_check "migrations_up_from_empty_db" "$detail"
else
  fail_check "migrations_up_from_empty_db" "$(tail -1 "$TMP_DIR/check1.log" 2>/dev/null); ${detail:-probe failed}"
fi

# --- Check 2: migrations up -> seed -> down -> clean -> up ---
DB_DOWN="$TMP_DIR/mig_down.db"
DETAIL2=""
if (cd "$TARGET_DIR" &&
  node scripts/migrate.mjs up --db "$DB_DOWN" >"$TMP_DIR/check2-up.log" 2>&1 &&
  node scripts/seed.mjs --db "$DB_DOWN" --products 5 --orders 10 --items-per-order 3 --seed 7 >"$TMP_DIR/check2-seed.log" 2>&1 &&
  node scripts/migrate.mjs down --db "$DB_DOWN" >"$TMP_DIR/check2-down.log" 2>&1) &&
  DETAIL2="$(node "$MIG_PROBE" --adapter "$ADAPTER" --db "$DB_DOWN" --command clean --tables products,orders,order_items 2>&1)" &&
  (cd "$TARGET_DIR" && node scripts/migrate.mjs up --db "$DB_DOWN" >"$TMP_DIR/check2-reup.log" 2>&1) &&
  DETAIL2="$DETAIL2; re-up: $(node "$MIG_PROBE" --adapter "$ADAPTER" --db "$DB_DOWN" --command ready --tables products,orders,order_items 2>&1)"; then
  pass_check "migrations_down_removes_schema_and_reup" "$DETAIL2"
else
  fail_check "migrations_down_removes_schema_and_reup" "$(tail -1 "$TMP_DIR/check2-down.log" 2>/dev/null; tail -1 "$TMP_DIR/check2-up.log" 2>/dev/null); ${DETAIL2:-probe failed}"
fi

# --- Prepare application database with a verifier-specific seed ---
APP_DB="$TMP_DIR/app.db"
SETUP_OK=1
if ! (cd "$TARGET_DIR" &&
  node scripts/migrate.mjs up --db "$APP_DB" >"$TMP_DIR/app-migrate.log" 2>&1 &&
  node scripts/seed.mjs --db "$APP_DB" --products "$PRODUCTS" --orders "$ORDERS" --items-per-order "$ITEMS_PER_ORDER" --seed "$SEED" >"$TMP_DIR/app-seed.log" 2>&1); then
  SETUP_OK=0
  echo "[INFO] app database setup failed: $(tail -1 "$TMP_DIR/app-migrate.log" 2>/dev/null; tail -1 "$TMP_DIR/app-seed.log" 2>/dev/null)"
else
  echo "[INFO] app database ready: $(tail -1 "$TMP_DIR/app-seed.log")"
fi

# --- Start the built server on the fixed verifier port ---
if [ "$SETUP_OK" = 1 ]; then
  (
    cd "$TARGET_DIR" &&
      exec env DATABASE_PATH="$APP_DB" PORT="$PORT" HOST="$HOST" ORIGIN="$BASE_URL" node build \
        >"$TMP_DIR/server.log" 2>&1
  ) &
  SERVER_PID=$!

  READY=0
  for _ in $(seq 1 60); do
    if curl -fsS -m 2 "$BASE_URL/api/health" >/dev/null 2>&1; then
      READY=1
      break
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      break
    fi
    sleep 0.25
  done
  if [ "$READY" != "1" ]; then
    SETUP_OK=0
    echo "[INFO] server failed to become ready: $(tail -5 "$TMP_DIR/server.log" 2>/dev/null | tr '\n' ' ')"
    kill "$SERVER_PID" 2>/dev/null
    wait "$SERVER_PID" 2>/dev/null
    SERVER_PID=""
  fi
fi

if [ "$SETUP_OK" = 1 ]; then
  BEFORE=$((PASSED + FAILED))
  HTTP_OUTPUT="$(node "$HTTP_CHECKS" \
    --base-url "$BASE_URL" \
    --db "$APP_DB" \
    --target-dir "$TARGET_DIR" \
    --threshold "$THRESHOLD" \
    --rounds "$ROUNDS" \
    --requests "$REQUESTS" 2>&1)"
  echo "$HTTP_OUTPUT"
  while IFS= read -r line; do
    case "$line" in
      "[PASS] "*) PASSED=$((PASSED + 1)) ;;
      "[FAIL] "*) FAILED=$((FAILED + 1)) ;;
    esac
  done <<< "$HTTP_OUTPUT"
  AFTER=$((PASSED + FAILED))
  REPORTED=$((AFTER - BEFORE))
  if [ "$REPORTED" -lt 6 ]; then
    MISSING=$((6 - REPORTED))
    for i in $(seq 1 "$MISSING"); do
      fail_check "http_checks_incomplete_$i" "expected 6 HTTP checks, received $REPORTED"
    done
  fi
else
  for name in \
    products_list_correctness \
    product_detail_correctness \
    api_regression_contracts \
    products_list_p95_under_threshold \
    products_detail_p95_under_threshold \
    load_error_rate_zero; do
    fail_check "$name" "skipped: app database setup or server start failed"
  done
fi

if [ "$PASSED" -eq 8 ] && [ "$FAILED" -eq 0 ]; then
  echo "8 passed, 0 failed"
  exit 0
fi
echo "${PASSED} passed, ${FAILED} failed"
exit 1