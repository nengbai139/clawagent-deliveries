#!/usr/bin/env bash
# 验收标准 4 的自证：
#   - solution（参考解）必须全部通过
#   - workspace（初始缺口实现）必须失败
#   - alternate（另一份独立正确实现）必须全部通过
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

run_target() {
  local target="$1"
  bash "$ROOT/verifier/verify.sh" \
    --target "$target" \
    --report "$TMP_DIR/${target}.report.md" \
    --summary-json "$TMP_DIR/${target}.json" \
    >"$TMP_DIR/${target}.log" 2>&1
  echo $?
}

solution_rc="$(run_target solution)"
workspace_rc="$(run_target workspace)"
alternate_rc="$(run_target alternate)"

echo "=== docs & license static check (expect exit 0) ==="
node "$ROOT/verifier/docs_check.mjs"
docs_rc=$?
echo

echo "=== solution (expect exit 0 / 15 PASS) ==="
cat "$TMP_DIR/solution.log"
echo
echo "=== workspace (expect non-zero / FAIL) ==="
cat "$TMP_DIR/workspace.log"
echo
echo "=== alternate (expect exit 0 / 15 PASS) ==="
cat "$TMP_DIR/alternate.log"
echo

status=0
if [[ "$docs_rc" -ne 0 ]]; then
  echo "SELFCHECK FAIL: docs_check exited $docs_rc (expected 0)" >&2
  status=1
fi
if [[ "$solution_rc" -ne 0 ]]; then
  echo "SELFCHECK FAIL: solution exited $solution_rc (expected 0)" >&2
  status=1
fi
if [[ "$workspace_rc" -eq 0 ]]; then
  echo "SELFCHECK FAIL: incomplete workspace exited 0 (expected non-zero)" >&2
  status=1
fi
if [[ "$alternate_rc" -ne 0 ]]; then
  echo "SELFCHECK FAIL: alternate exited $alternate_rc (expected 0)" >&2
  status=1
fi

if [[ "$status" -eq 0 ]]; then
  echo "SELFCHECK PASS: solution=exit $solution_rc, workspace=exit $workspace_rc, alternate=exit $alternate_rc"
else
  echo "SELFCHECK FAILED"
fi
exit "$status"