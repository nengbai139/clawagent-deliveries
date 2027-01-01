#!/usr/bin/env bash
# 独立 verifier：默认验证 ../reference；也可传 workspace 或任意实现目录。
#   bash verifier/verify.sh reference
#   bash verifier/verify.sh workspace
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_ARG="${1:-../reference}"
case "$TARGET_ARG" in
  workspace|reference) TARGET="../$TARGET_ARG" ;;
  *) TARGET="$TARGET_ARG" ;;
esac

cd "$HERE"
export GOTOOLCHAIN="${GOTOOLCHAIN:-local}"
exec go run . -target "$TARGET"
