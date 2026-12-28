#!/usr/bin/env bash
# Overlay the reference solution onto a target workspace directory.
# Usage: ./apply_reference_solution.sh <target-workspace-dir>
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <target-workspace-dir>" >&2
  exit 2
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="$1"

cp -r "$SRC/src/." "$TARGET/src/"
cp -r "$SRC/db/." "$TARGET/db/"
echo "Reference solution applied to $TARGET"
