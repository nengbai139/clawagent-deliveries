#!/usr/bin/env bash
# Run the 20-thread x 50-deduction concurrency check against the reference solution.
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
MVN_CMD="$(find_mvn)"
ensure_postgres

TMP="$(mktemp -d /tmp/b4-concurrency.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

REF="$TMP/reference"
copy_workspace "$REF"
overlay_reference "$REF"
install_pristine_tests "$REF"

REPORT="$TMP/concurrency-report.txt"
export CONCURRENCY_REPORT="$REPORT"

set +e
(cd "$REF" && "$MVN_CMD" -q -Dtest=InventoryConcurrencyTest#concurrentDeductionsNeverOversell test) \
  >"$TMP/concurrency.log" 2>&1
rc=$?
set -e

if [ -f "$REPORT" ]; then
  cat "$REPORT"
fi

if [ "$rc" -ne 0 ]; then
  tail -80 "$TMP/concurrency.log"
  echo "CONCURRENCY_CHECK_FAILED"
  exit 1
fi

if grep -q '^CONCURRENCY_TOTAL_ERROR=0$' "$REPORT"; then
  echo "CONCURRENCY_TOTAL_ERROR=0"
else
  echo "CONCURRENCY_TOTAL_ERROR_NONZERO"
  exit 1
fi
