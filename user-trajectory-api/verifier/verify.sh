#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

TARGET="solution"
REPORT="$ROOT/verifier/report.md"
SUMMARY_JSON=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="${2:-}"
      shift 2
      ;;
    --report)
      REPORT="${2:-}"
      shift 2
      ;;
    --summary-json)
      SUMMARY_JSON="${2:-}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: bash verifier/verify.sh [--target solution|workspace|alternate] [--report <path>] [--summary-json <path>]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

case "$TARGET" in
  solution)
    SERVER_DIR="$ROOT/solution/server"
    SERVER_ENTRY="index.js"
    CLIENT_DIR="$ROOT/solution/client"
    ;;
  workspace)
    SERVER_DIR="$ROOT/workspace/server"
    SERVER_ENTRY="index.js"
    CLIENT_DIR="$ROOT/workspace/client"
    ;;
  alternate)
    SERVER_DIR="$ROOT/verifier/fixtures/alternate"
    SERVER_ENTRY="server.js"
    CLIENT_DIR="$ROOT/verifier/fixtures/alternate/client"
    ;;
  *)
    echo "Invalid --target '$TARGET' (expected: solution | workspace | alternate)" >&2
    exit 2
    ;;
esac

if ! command -v node >/dev/null 2>&1; then
  echo "node is required but was not found in PATH" >&2
  exit 2
fi

if [[ ! -d "$ROOT/workspace/server/node_modules" ]]; then
  echo "[verify] installing workspace/server dependencies (npm install --prefix workspace/server)"
  npm install --prefix "$ROOT/workspace/server" --no-audit --no-fund
fi
if [[ ! -d "$ROOT/workspace/client/node_modules" ]]; then
  echo "[verify] installing workspace/client dependencies (npm install --prefix workspace/client)"
  npm install --prefix "$ROOT/workspace/client" --no-audit --no-fund
fi

export NODE_PATH="$ROOT/workspace/server/node_modules${NODE_PATH:+:$NODE_PATH}"

ARGS=(
  --server-dir "$SERVER_DIR"
  --server-entry "$SERVER_ENTRY"
  --client-dir "$CLIENT_DIR"
  --deps-client "$ROOT/workspace/client"
  --target-label "$TARGET"
  --report "$REPORT"
)
if [[ -n "$SUMMARY_JSON" ]]; then
  ARGS+=(--summary-json "$SUMMARY_JSON")
fi

exec node "$ROOT/verifier/run_cases.mjs" "${ARGS[@]}"