#!/usr/bin/env bash
# Negative checks for acceptance criterion 4:
#   an incomplete implementation (workspace/) and deliberate "test-gaming" mutants
#   must all be rejected by the verifier.
#
# Usage: bash verifier/mutants/run_mutants.sh
# Exit code 0 means every mutant was caught (the expected outcome).

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
VERIFIER_DIR="$ROOT_DIR/verifier"
REF_BACKEND="$ROOT_DIR/reference-solution/backend-src"
REF_FRONTEND="$ROOT_DIR/reference-solution/frontend-src"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/b5-mutants.XXXXXX")"
FAILED=0

run_backend_mutant() {
  local name="$1"
  local dir="$WORK_DIR/$name/backend"
  mkdir -p "$WORK_DIR/$name"
  cp -r "$REF_BACKEND" "$dir"
  rm -rf "$dir/target"
  python3 "$SCRIPT_DIR/mutate.py" "$name" "$dir" || { FAILED=1; return; }
  echo ""
  echo "================ mutant: $name (expect verifier FAIL) ================"
  BACKEND_DIR="$dir" FRONTEND_DIR="$REF_FRONTEND" REBUILD_BACKEND=1 \
    bash "$VERIFIER_DIR/verify.sh" --http-only >"$WORK_DIR/$name.log" 2>&1
  local rc=$?
  tail -12 "$WORK_DIR/$name.log"
  if [ "$rc" -ne 0 ]; then
    echo "RESULT $name: caught by verifier (exit $rc) — expected"
  else
    echo "RESULT $name: NOT CAUGHT (verifier passed) — unexpected"
    FAILED=1
  fi
}

run_frontend_mutant() {
  local name="$1"
  local dir="$WORK_DIR/$name/frontend"
  mkdir -p "$WORK_DIR/$name"
  cp -r "$REF_FRONTEND" "$dir"
  rm -rf "$dir/node_modules" "$dir/dist"
  python3 "$SCRIPT_DIR/mutate.py" "$name" "$dir" || { FAILED=1; return; }
  echo ""
  echo "================ mutant: $name (expect verifier FAIL) ================"
  BACKEND_DIR="$REF_BACKEND" FRONTEND_DIR="$dir" REBUILD_BACKEND=0 \
    bash "$VERIFIER_DIR/verify.sh" --functional-only --no-frontend-build >"$WORK_DIR/$name.log" 2>&1
  local rc=$?
  tail -15 "$WORK_DIR/$name.log"
  if [ "$rc" -ne 0 ]; then
    echo "RESULT $name: caught by verifier (exit $rc) — expected"
  else
    echo "RESULT $name: NOT CAUGHT (verifier passed) — unexpected"
    FAILED=1
  fi
}

run_backend_mutant no_stock_check
run_backend_mutant no_four_eyes
run_backend_mutant ignore_status_filter
run_frontend_mutant hardcoded_summary

echo ""
echo "Mutant work dir: $WORK_DIR"
if [ "$FAILED" = "0" ]; then
  echo "All mutants caught"
  exit 0
else
  echo "Some mutants were NOT caught"
  exit 1
fi
