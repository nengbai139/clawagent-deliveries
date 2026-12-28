#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFIER_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
TARGET="${1:?usage: functional_check.sh <target-workspace-dir>}"

exec node "${VERIFIER_DIR}/lib/functional_check.cjs" "${TARGET}"