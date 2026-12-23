#!/usr/bin/env bash
# Apply solution/patch.diff to a throwaway copy of the starter code and run
# the seven grading tests. The vulnerable starter itself intentionally fails
# 5/7 tests; this script verifies the reference solution passes 7/7.
# No external patch(1) binary is required: materialize_patch() applies the diff
# with the Python standard library (see rubric.py::apply_unified_diff).
set -euo pipefail

TASK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
if [[ "${PYTHON_BIN}" == */* && "${PYTHON_BIN}" != /* ]]; then
  PYTHON_BIN="$(cd "$(dirname "$PYTHON_BIN")" && pwd)/$(basename "$PYTHON_BIN")"
fi

TMP_DIR="$("$PYTHON_BIN" - "$TASK_DIR" <<'PY'
import sys
from pathlib import Path

task_dir = Path(sys.argv[1])
sys.path.insert(0, str(task_dir))
import rubric

print(rubric.materialize_patch(task_dir / "solution" / "patch.diff", task_dir), end="")
PY
)"
trap 'rm -rf "$TMP_DIR"' EXIT

cp -r "$TASK_DIR/tests" "$TMP_DIR/tests"
cp "$TASK_DIR/pytest.ini" "$TMP_DIR/pytest.ini"
cd "$TMP_DIR"
"$PYTHON_BIN" -m pytest tests/ -q --tb=short
