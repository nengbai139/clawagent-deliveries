#!/usr/bin/env bash
# Optional: populate offline dependency caches while network is available.
# After this completes, `OFFLINE=1 bash verifier/verify.sh` can run without network
# (Maven wrapper distribution itself must already be cached in ~/.m2/wrapper, or
#  a system `mvn` 3.9+ must be on PATH).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OFFLINE_DIR="$ROOT_DIR/offline-repo"
mkdir -p "$OFFLINE_DIR/m2" "$OFFLINE_DIR/npm-cache"

echo "==> Caching Maven dependencies into offline-repo/m2"
for proj in reference-solution/backend-src workspace/backend verifier/alt-implementation/backend; do
  echo "  - $proj"
  ( cd "$ROOT_DIR/$proj" && ./mvnw -q -Dmaven.repo.local="$OFFLINE_DIR/m2" -DskipTests package )
done

echo "==> Caching npm packages into offline-repo/npm-cache"
for proj in reference-solution/frontend-src workspace/frontend verifier/alt-implementation/frontend verifier; do
  echo "  - $proj"
  ( cd "$ROOT_DIR/$proj" && npm install --no-audit --no-fund --cache "$OFFLINE_DIR/npm-cache" )
done

echo "Offline caches prepared under $OFFLINE_DIR"
echo "Run offline verification with: OFFLINE=1 bash $ROOT_DIR/verifier/verify.sh"
