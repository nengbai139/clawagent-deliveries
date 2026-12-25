#!/usr/bin/env bash
# B5 订单中心 · verifier 自检矩阵（验收标准 4 的可复核证据）
#
# 对每个变体：复制 workspace 到临时目录 -> 覆盖补丁 -> 用全新 H2 内存库起后端 + Vite 前端 -> 跑 verify.py
#   期望 PASS：reference / alt1 / alt2（三种不同正确实现都要过）
#   期望 FAIL：initial / mutant-backend-only / mutant-frontend-only / mutant-no-idempotency / mutant-no-tx / mutant-stub
#
# 用法：
#   bash selfcheck.sh [--only <variant>]
# 复用环境变量：B5_PYTHON B5_MVN B5_MVN_ARGS B5_SELFCHECK_API_PORT(18081) B5_SELFCHECK_FRONTEND_PORT(15173)
# 完整日志写到 verifier/.run/selfcheck/<variant>/run.log

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
WORKSPACE="$ROOT_DIR/workspace"
API_PORT="${B5_SELFCHECK_API_PORT:-18081}"
FRONTEND_PORT="${B5_SELFCHECK_FRONTEND_PORT:-15173}"
OUT_ROOT="${B5_SELFCHECK_LOG_DIR:-$SCRIPT_DIR/.run/selfcheck}"

ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="${2:-}"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

VARIANTS=(
  "initial:PASS_NEVER"
  "reference:PASS"
  "alt1:PASS"
  "alt2:PASS"
  "mutant-backend-only:FAIL"
  "mutant-frontend-only:FAIL"
  "mutant-no-idempotency:FAIL"
  "mutant-no-tx:FAIL"
  "mutant-stub:FAIL"
)
# initial 期望 FAIL（初始 workspace 必须被 verifier 判失败）
EXPECT_INITIAL="FAIL"

mkdir -p "$OUT_ROOT"
TMP_ROOT="$(mktemp -d /tmp/b5-selfcheck.XXXXXX)"
cleanup_tmp() { rm -rf "$TMP_ROOT"; }
trap cleanup_tmp EXIT

overall=0
rows=()
printf '%-26s %-8s %-8s %-4s %-12s %s\n' "VARIANT" "EXPECTED" "ACTUAL" "RC" "CHECKS" "FAILED_CHECKS"
printf '%s\n' "----------------------------------------------------------------------------------------------------"

for entry in "${VARIANTS[@]}"; do
  variant="${entry%%:*}"
  expected="${entry#*:}"
  [ "$expected" = "PASS_NEVER" ] && expected="$EXPECT_INITIAL"
  if [ -n "$ONLY" ] && [ "$variant" != "$ONLY" ]; then
    continue
  fi

  dest="$TMP_ROOT/$variant"
  mkdir -p "$dest/workspace/frontend"
  tar -C "$WORKSPACE" \
      --exclude='backend/target' --exclude='frontend/node_modules' --exclude='frontend/dist' \
      -cf - . | tar -C "$dest/workspace" -xf -
  ln -s "$WORKSPACE/frontend/node_modules" "$dest/workspace/frontend/node_modules"

  if [ "$variant" != "initial" ]; then
    bash "$ROOT_DIR/solution/apply.sh" "$variant" "$dest/workspace" >/dev/null || {
      echo "apply failed for $variant" >&2; overall=1; continue
    }
  fi

  vlog="$OUT_ROOT/$variant"
  mkdir -p "$vlog"
  run_log="$vlog/run.log"
  : >"$run_log"

  env B5_WORKSPACE="$dest/workspace" \
      B5_LOG_DIR="$vlog" \
      B5_SERVER_PORT="$API_PORT" \
      B5_FRONTEND_PORT="$FRONTEND_PORT" \
      bash "$SCRIPT_DIR/run.sh" --local-db >"$run_log" 2>&1
  rc=$?

  passed_line="$(grep -E '^CHECKS_TOTAL=' "$run_log" | tail -1)"
  checks_col="${passed_line#CHECKS_TOTAL=}"
  failed_checks="$(grep -E '^FAILED_CHECK=' "$run_log" | sed 's/^FAILED_CHECK=//' | paste -sd, -)"
  if grep -q '^ALL_CHECKS_PASSED$' "$run_log"; then
    actual="PASS"
  elif grep -q '^FAILED_CHECK=' "$run_log"; then
    actual="FAIL"
  else
    actual="ERROR"
  fi
  [ -z "$failed_checks" ] && failed_checks="-"
  [ -z "$checks_col" ] && checks_col="n/a"

  mark="ok"
  if [ "$actual" != "$expected" ]; then
    mark="MISMATCH"
    overall=1
  fi
  printf '%-26s %-8s %-8s %-4s %-12s %s  [%s]\n' "$variant" "$expected" "$actual" "$rc" "$checks_col" "$failed_checks" "$mark"
  if [ "$actual" = "ERROR" ]; then
    tail -n 15 "$run_log" | sed 's/^/    | /'
  fi
  rows+=("$variant|$expected|$actual|$rc|$checks_col|$failed_checks")
  rm -rf "$dest"
done

echo ""
echo "logs under: $OUT_ROOT"
if [ "$overall" -eq 0 ]; then
  echo "SELFCHECK_MATRIX_OK"
else
  echo "SELFCHECK_MATRIX_MISMATCH"
fi
exit "$overall"
