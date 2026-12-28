#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE="${BUNDLE_ROOT}/workspace"
ALT="${BUNDLE_ROOT}/verifier/fixtures/alt_solution"
VERIFIER="${BUNDLE_ROOT}/verifier/run.sh"

if ! command -v node >/dev/null 2>&1; then
  echo "node not found; Node.js >= 18 is required" >&2
  exit 2
fi

echo "NODE $(node --version)"

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/wxdt-pos.XXXXXX")"
cleanup() {
  rm -rf "${TMP_ROOT}"
}
trap cleanup EXIT

CASE_DIR="${TMP_ROOT}/alt_solution"
mkdir -p "${CASE_DIR}"
cp -R "${WORKSPACE}/." "${CASE_DIR}/"
cp -R "${ALT}/." "${CASE_DIR}/"

echo "=== positive case: alternative equivalent implementation ==="
out=""
rc=0
set +e
out="$(bash "${VERIFIER}" --no-devtool --target "${CASE_DIR}" 2>&1)"
rc=$?
set -e
printf '%s\n' "${out}"

if [[ ${rc} -eq 0 && "${out}" == *"RESULT: PASS"* ]]; then
  echo "POSITIVE_CASE=ACCEPTED"
  echo "PASS"
  exit 0
fi

echo "RESULT: FAIL (alternative correct implementation rejected)"
exit 1