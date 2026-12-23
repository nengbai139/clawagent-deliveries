#!/usr/bin/env bash
# 订单 19007 · verifier 入口
# 用法：
#   bash run.sh --local [--workspace DIR]   # 默认：无 nginx 依赖（Node mock proxy 按 nginx 配置转发）
#   bash run.sh --nginx [--workspace DIR]   # 使用本机 nginx 1.24 直接加载 workspace/nginx/default.conf
set -u

DIR="$(cd "$(dirname "$0")" && pwd)"
MODE="local"
WORKSPACE="$DIR/../workspace"

while [ $# -gt 0 ]; do
  case "$1" in
    --local) MODE="local"; shift ;;
    --nginx) MODE="nginx"; shift ;;
    --workspace) WORKSPACE="$2"; shift 2 ;;
    -h|--help)
      echo "usage: bash run.sh [--local|--nginx] [--workspace DIR]"
      exit 0
      ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ ! -f "$WORKSPACE/server/app.js" ] || [ ! -f "$WORKSPACE/nginx/default.conf" ]; then
  echo "[FAIL] verifier.workspace - workspace not found: $WORKSPACE" >&2
  exit 2
fi
if [ "$MODE" = "nginx" ] && ! command -v nginx >/dev/null 2>&1; then
  echo "[FAIL] verifier.nginx - nginx binary not found (use --local)" >&2
  exit 2
fi

export VERIFIER_MODE="$MODE"
export VERIFIER_WORKSPACE="$(cd "$WORKSPACE" && pwd)"
export VERIFIER_DEPS_WORKSPACE="$VERIFIER_WORKSPACE"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/verifier-19007-XXXXXX")"
export VERIFIER_TMP_ROOT="$TMP_ROOT"
trap 'rm -rf "$TMP_ROOT"' EXIT

# 输出用仓库相对路径（评审照着复核时可读），不在 git 仓库内时退回原始路径
DISPLAY_WORKSPACE="$VERIFIER_WORKSPACE"
if command -v git >/dev/null 2>&1; then
  REPO_ROOT="$(git -C "$DIR" rev-parse --show-toplevel 2>/dev/null || true)"
  if [ -n "$REPO_ROOT" ]; then
    REL_WORKSPACE="$(realpath --relative-to="$REPO_ROOT" "$VERIFIER_WORKSPACE" 2>/dev/null || true)"
    case "$REL_WORKSPACE" in
      ""|/*|..*) ;;
      *) DISPLAY_WORKSPACE="$REL_WORKSPACE" ;;
    esac
  fi
fi
echo "verifier 19007: mode=$MODE workspace=$DISPLAY_WORKSPACE node=$(node --version)"
RAW="$TMP_ROOT/results.txt"
: > "$RAW"

for name in health functional recovery regression; do
  OUT="$TMP_ROOT/out-$name.txt"
  bash "$DIR/checks/$name.sh" > "$OUT" 2>&1
  RC=$?
  if [ $RC -ne 0 ] && ! grep -q '^\[FAIL\]' "$OUT"; then
    echo "[FAIL] verifier.$name - check script exited $RC" >> "$OUT"
  fi
  cat "$OUT" >> "$RAW"
  cat "$OUT"
done

PASS="$(grep -c '^\[PASS\]' "$RAW" || true)"
FAIL="$(grep -c '^\[FAIL\]' "$RAW" || true)"
TOTAL=$((PASS + FAIL))
echo "----"
echo "summary: $PASS passed, $FAIL failed (total $TOTAL checks)"

if [ "$FAIL" -ne 0 ] || [ "$PASS" -lt 12 ]; then
  exit 1
fi
exit 0
