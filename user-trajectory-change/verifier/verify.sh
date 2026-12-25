#!/usr/bin/env bash
# 验收入口：启动被测服务（或复用已运行服务），依次运行 func / regression / perf 三个测试文件。
# 环境变量：
#   TARGET_DIR     被测实现目录（相对仓库根，默认 solution）
#   PORT/HOST      API 端口与监听地址（默认 3100 / 127.0.0.1）
#   API_URL        直接指定已运行服务地址
#   VERIFY_ROUNDS  全量轮数（默认 3，每轮取中位数口径见 perf.test.js）
#   PERF_P95_MS    性能 P95 阈值毫秒（默认 250）
#   VERBOSE=1      打印每个用例的 TAP 明细
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

TARGET_ARG="${TARGET_DIR:-solution}"
case "$TARGET_ARG" in
  /*) TARGET_DIR="$TARGET_ARG" ;;
  *) TARGET_DIR="$ROOT/$TARGET_ARG" ;;
esac

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-3100}"
API_URL="${API_URL:-http://${HOST}:${PORT}}"
VERIFY_ROUNDS="${VERIFY_ROUNDS:-3}"
PERF_P95_MS="${PERF_P95_MS:-250}"
VERBOSE="${VERBOSE:-0}"
export API_URL PERF_P95_MS

SERVER_PID=""
LOG_FILE="$(mktemp)"

cleanup() {
  if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  rm -f "$LOG_FILE"
}
trap cleanup EXIT

is_up() {
  node -e 'fetch(process.argv[1] + "/api/trajectory/rule").then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))' "$API_URL" >/dev/null 2>&1
}

if is_up; then
  echo "[verify] using running server at $API_URL (target=$TARGET_ARG)"
else
  echo "[verify] starting target server: $TARGET_ARG/server/index.js (PORT=$PORT, HOST=$HOST)"
  PORT="$PORT" HOST="$HOST" node "$TARGET_DIR/server/index.js" >"$LOG_FILE" 2>&1 &
  SERVER_PID=$!
  ready=0
  for _ in $(seq 1 100); do
    if is_up; then
      ready=1
      break
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      break
    fi
    sleep 0.1
  done
  if [ "$ready" -ne 1 ]; then
    echo "[verify] target server failed to become ready at $API_URL"
    cat "$LOG_FILE" 2>/dev/null || true
    echo "VERIFY FAIL"
    exit 1
  fi
fi

TEST_FILES=(func.test.js regression.test.js perf.test.js)
overall_fail=0
per_round_tests=0
total_failures=0
total_errors=0
perf_line=""

for round in $(seq 1 "$VERIFY_ROUNDS"); do
  echo "[verify] round ${round}/${VERIFY_ROUNDS}"
  round_fail=0
  round_tests=0
  round_pass=0
  round_fail_count=0

  for file in "${TEST_FILES[@]}"; do
    tap_file="$(mktemp)"
    API_URL="$API_URL" node --test --test-reporter=tap "$SCRIPT_DIR/$file" >"$tap_file" 2>&1
    rc=$?

    tests=$(awk '$1 == "#" && $2 == "tests" { value = $3 } END { print value + 0 }' "$tap_file")
    pass=$(awk '$1 == "#" && $2 == "pass" { value = $3 } END { print value + 0 }' "$tap_file")
    fail=$(awk '$1 == "#" && $2 == "fail" { value = $3 } END { print value + 0 }' "$tap_file")

    if [ "$rc" -eq 0 ] && [ "$fail" -eq 0 ]; then
      echo "  PASS ${file} (${tests} tests, ${pass} passed, ${fail} failed)"
      if [ "$VERBOSE" = "1" ]; then
        sed 's/^/    | /' "$tap_file"
      fi
    else
      echo "  FAIL ${file} (${tests} tests, ${pass} passed, ${fail} failed, exit=${rc})"
      round_fail=1
      sed 's/^/    | /' "$tap_file" | head -n 200
    fi

    pline="$(grep -m1 '\[perf\]' "$tap_file" | sed 's/^# //' || true)"
    if [ -n "$pline" ]; then
      perf_line="$pline"
    fi

    round_tests=$((round_tests + tests))
    round_pass=$((round_pass + pass))
    round_fail_count=$((round_fail_count + fail))
    if [ "$rc" -ne 0 ] && [ "$fail" -eq 0 ]; then
      round_fail_count=$((round_fail_count + 1))
    fi
    rm -f "$tap_file"
  done

  echo "  round ${round} summary: 3 files, ${round_tests} tests, ${round_pass} passed, ${round_fail_count} failures"
  per_round_tests="$round_tests"
  total_failures=$((total_failures + round_fail_count))
  if [ "$round_fail" -ne 0 ]; then
    overall_fail=1
    total_errors=$((total_errors + 1))
  fi
done

if [ -n "$perf_line" ]; then
  echo "$perf_line"
fi
echo "3 files, ${per_round_tests} tests, ${total_failures} failures"
if [ "$overall_fail" -eq 0 ]; then
  echo "VERIFY PASS"
  exit 0
fi
echo "VERIFY FAIL"
exit 1
