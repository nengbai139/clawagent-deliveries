#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NODE_BIN="${NODE_BIN:-node}"
CANDIDATE="${1:-$SCRIPT_DIR/../reference_solution}"
WX_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$WX_ROOT/.." && pwd)"
CANDIDATE_DIR="$(cd "$(dirname "$CANDIDATE")" 2>/dev/null && pwd || true)"
if [ -n "$CANDIDATE_DIR" ]; then
  CANDIDATE_ABS="$CANDIDATE_DIR/$(basename "$CANDIDATE")"
else
  CANDIDATE_ABS="$CANDIDATE"
fi
case "$CANDIDATE_ABS" in
  "$REPO_ROOT"/*) CANDIDATE_DISPLAY="${CANDIDATE_ABS#$REPO_ROOT/}" ;;
  *) CANDIDATE_DISPLAY="$CANDIDATE" ;;
esac

echo "wx_requirement_change verifier"
echo "node: $($NODE_BIN --version) ($(uname -s) $(uname -m))"
echo "candidate overlay: $CANDIDATE_DISPLAY"

fail=0
run_check() {
  local name="$1"
  shift
  echo "--- $name ---"
  if "$NODE_BIN" "$@"; then
    :
  else
    fail=1
  fi
}

run_check "artifacts" "$SCRIPT_DIR/checks/artifacts_check.js"
run_check "startup" "$SCRIPT_DIR/checks/startup_check.js"
run_check "functional" "$SCRIPT_DIR/checks/functional_check.js" "$CANDIDATE"
run_check "regression" "$SCRIPT_DIR/checks/regression_check.js" "$CANDIDATE"
run_check "behavior" "$SCRIPT_DIR/checks/behavior_check.js" "$CANDIDATE"
run_check "sources" "$SCRIPT_DIR/checks/sources_check.js"
run_check "config" "$SCRIPT_DIR/checks/config_check.js"
run_check "self_check" "$SCRIPT_DIR/checks/self_check.js"

echo "----------------------------------------"
if [ "$fail" -eq 0 ]; then
  echo "ALL CHECKS PASSED"
  exit 0
fi
echo "SOME CHECKS FAILED"
exit 1
