#!/usr/bin/env bash
# Main verifier entrypoint for the B4 e-commerce security hardening task.
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

MVN_CMD="$(find_mvn)"
ensure_postgres

echo "=== [1/6] criterion 2: reference passes, empty submission fails ==="
"$B4_DIR/verifier/criterion2_check.sh"

echo "=== [2/6] migration up/down check ==="
"$B4_DIR/verifier/migration_check.sh"

echo "=== [3/6] concurrency check ==="
"$B4_DIR/verifier/concurrency_check.sh"

echo "=== [4/6] mutation testing ==="
python3 "$B4_DIR/verifier/mutation_runner.py"

echo "=== [5/6] hardcoded-secret scan ==="
python3 "$B4_DIR/verifier/secret_scan.py"

echo "=== [6/6] delivery acceptance self-tests ==="
python3 -m unittest -v "$B4_DIR/verifier/test_delivery_acceptance.py"

echo "ALL_VERIFIER_CHECKS_DONE"
