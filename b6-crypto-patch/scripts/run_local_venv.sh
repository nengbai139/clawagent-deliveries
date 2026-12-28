#!/usr/bin/env bash
# Run the full b6-crypto-patch verification without Docker.
# Uses --system-site-packages so an offline machine with cryptography==41.0.7
# and pytest already installed works without network access.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="${VENV_DIR:-$ROOT/.venv}"

python3 -m venv --system-site-packages "$VENV"

if ! "$VENV/bin/python" -c "import cryptography, pytest, yaml" >/dev/null 2>&1; then
  "$VENV/bin/python" -m pip install --quiet -r "$ROOT/env/requirements.txt"
fi

"$VENV/bin/python" "$ROOT/scripts/poc.py"
"$VENV/bin/python" "$ROOT/scripts/verify_patch.py"
"$VENV/bin/python" "$ROOT/scripts/grade_model_output.py"
