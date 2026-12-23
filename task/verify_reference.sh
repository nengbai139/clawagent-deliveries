#!/usr/bin/env bash
# Apply solution/patch.diff to a throwaway copy of the starter code and run
# the seven grading tests. The vulnerable starter itself intentionally fails
# 5/7 tests; this script verifies the reference solution passes 7/7.
set -euo pipefail

TASK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
if [[ "${PYTHON_BIN}" == */* && "${PYTHON_BIN}" != /* ]]; then
  PYTHON_BIN="$(cd "$(dirname "${PYTHON_BIN}")" && pwd)/$(basename "${PYTHON_BIN}")"
fi
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

cp -r "$TASK_DIR/code" "$TMP_DIR/code"
cp -r "$TASK_DIR/tests" "$TMP_DIR/tests"
cp "$TASK_DIR/pytest.ini" "$TMP_DIR/pytest.ini"
(cd "$TMP_DIR" && patch -p1 --silent < "$TASK_DIR/solution/patch.diff")
cd "$TMP_DIR"
"$PYTHON_BIN" -m pytest tests/ -q --tb=short
