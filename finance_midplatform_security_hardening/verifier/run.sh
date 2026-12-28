#!/usr/bin/env bash
# 判分入口：默认对 workspace/ 判分；--solution <dir> 可切换为任一提交通道（如 reference_solution/）。
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE_DIR="${PROJECT_DIR}/workspace"
SOLUTION_DIR="${WORKSPACE_DIR}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --solution)
      if [ "$#" -lt 2 ]; then
        echo "usage: run.sh [--solution <dir>]" >&2
        exit 2
      fi
      SOLUTION_DIR="$2"
      shift 2
      ;;
    --workspace)
      if [ "$#" -lt 2 ]; then
        echo "usage: run.sh [--workspace <dir>]" >&2
        exit 2
      fi
      WORKSPACE_DIR="$2"
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

CHECKS=(functional_check security_check migration_check concurrency_check)
OVERALL=0
for check in "${CHECKS[@]}"; do
  "${PYTHON_BIN}" "${SCRIPT_DIR}/checks/${check}.py" --workspace "${WORKSPACE_DIR}" --solution "${SOLUTION_DIR}"
  status=$?
  if [ "${status}" -ne 0 ]; then
    OVERALL=1
  fi
done

if [ "${OVERALL}" -eq 0 ]; then
  echo "OVERALL: PASS"
else
  echo "OVERALL: FAIL"
fi
exit "${OVERALL}"