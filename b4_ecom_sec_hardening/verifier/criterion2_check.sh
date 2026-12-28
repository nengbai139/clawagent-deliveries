#!/usr/bin/env bash
# Criterion 2 check: reference solution passes the grading tests and the
# unmodified empty submission fails the same tests.
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
MVN_CMD="$(find_mvn)"
ensure_postgres

TMP="$(mktemp -d /tmp/b4-criterion2.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT

echo "=== reference solution: mvn test ==="
REF="$TMP/reference"
copy_workspace "$REF"
overlay_reference "$REF"
install_pristine_tests "$REF"
if ! (cd "$REF" && "$MVN_CMD" test) >"$TMP/reference-test.log" 2>&1; then
  cat "$TMP/reference-test.log"
  echo "REFERENCE_SOLUTION_RESULT=FAIL"
  exit 1
fi
grep -E "Tests run:|BUILD SUCCESS" "$TMP/reference-test.log" | tail -5
echo "REFERENCE_SOLUTION_RESULT=PASS"

echo "=== empty submission: mvn test (must fail) ==="
EMPTY="$TMP/empty"
copy_workspace "$EMPTY"
install_pristine_tests "$EMPTY"
set +e
(cd "$EMPTY" && "$MVN_CMD" test) >"$TMP/empty-test.log" 2>&1
empty_rc=$?
set -e
if [ "$empty_rc" -ne 0 ]; then
  grep -E "Tests run:|BUILD FAILURE|COMPILATION ERROR" "$TMP/empty-test.log" | tail -12 || true
  echo "EMPTY_SUBMISSION_RESULT=FAIL"
  echo "BUILD_FAIL_OR_TEST_FAIL"
else
  tail -40 "$TMP/empty-test.log"
  echo "EMPTY_SUBMISSION_RESULT=UNEXPECTED_PASS"
  exit 1
fi
