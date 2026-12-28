#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TARGET=""
TARGET_LABEL="reference_solution"
SKIP_REGRESSION=0
NO_DEVTOOL=0

usage() {
  cat <<'EOF'
usage: bash verifier/run.sh [--no-devtool] [--target DIR] [--skip-regression]

  (no --target)     evaluate workspace/ with reference_solution/ overlaid
  --target DIR      evaluate an already-assembled candidate workspace
  --no-devtool      headless Node.js mock checks only (no WeChat DevTools needed)
  --skip-regression skip the equivalent-implementation regression card
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-devtool)
      NO_DEVTOOL=1
      shift
      ;;
    --target)
      TARGET="${2:?--target requires a directory}"
      TARGET_LABEL="$(basename "${TARGET}")"
      shift 2
      ;;
    --skip-regression)
      SKIP_REGRESSION=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v node >/dev/null 2>&1; then
  echo "node not found; Node.js >= 18 is required" >&2
  exit 2
fi

NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if (( NODE_MAJOR < 18 )); then
  echo "Node.js >= 18 is required (found $(node --version))" >&2
  exit 2
fi

if [[ "${NO_DEVTOOL}" -eq 1 ]]; then
  echo "MODE headless-mock (--no-devtool)"
else
  DEVTOOL_CLI="${WECHAT_DEVTOOLS_CLI:-}"
  if [[ -n "${DEVTOOL_CLI}" && -x "${DEVTOOL_CLI}" ]]; then
    echo "MODE devtools+mock (${DEVTOOL_CLI})"
  else
    echo "NOTE  WeChat DevTools CLI not configured; running headless mock checks (use --no-devtool to silence)"
  fi
fi

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/wxdt-run.XXXXXX")"
cleanup() {
  rm -rf "${TMP_ROOT}"
}
trap cleanup EXIT

EVAL_DIR=""
if [[ -n "${TARGET}" ]]; then
  if [[ ! -d "${TARGET}" ]]; then
    echo "target directory not found: ${TARGET}" >&2
    exit 2
  fi
  EVAL_DIR="$(cd "${TARGET}" && pwd)"
else
  EVAL_DIR="${TMP_ROOT}/reference"
  mkdir -p "${EVAL_DIR}"
  cp -R "${BUNDLE_ROOT}/workspace/." "${EVAL_DIR}/"
  if [[ ! -d "${BUNDLE_ROOT}/reference_solution" ]]; then
    echo "reference_solution/ not found" >&2
    exit 2
  fi
  cp -R "${BUNDLE_ROOT}/reference_solution/." "${EVAL_DIR}/"
fi

echo "TARGET ${TARGET_LABEL} (node $(node --version))"

rc_functional=0
rc_deploy=0
rc_regression=0

bash "${SCRIPT_DIR}/suite/functional_check.sh" "${EVAL_DIR}" || rc_functional=$?
bash "${SCRIPT_DIR}/suite/deploy_check.sh" "${EVAL_DIR}" || rc_deploy=$?

if [[ "${SKIP_REGRESSION}" -eq 1 ]]; then
  echo "SKIP  regression card (--skip-regression)"
  rc_regression=0
else
  bash "${SCRIPT_DIR}/suite/regression_check.sh" "${EVAL_DIR}" || rc_regression=$?
fi

status_of() {
  if [[ "$1" -eq 0 ]]; then
    echo "PASS"
  else
    echo "FAIL"
  fi
}

f_status="$(status_of "${rc_functional}")"
d_status="$(status_of "${rc_deploy}")"
r_status="$(status_of "${rc_regression}")"

if [[ "${SKIP_REGRESSION}" -eq 1 ]]; then
  echo "SUMMARY functional=${f_status} deploy=${d_status} regression=SKIPPED"
else
  echo "SUMMARY functional=${f_status} deploy=${d_status} regression=${r_status}"
fi

if [[ "${rc_functional}" -eq 0 && "${rc_deploy}" -eq 0 && "${rc_regression}" -eq 0 ]]; then
  echo "RESULT: PASS"
  exit 0
fi

echo "RESULT: FAIL"
exit 1