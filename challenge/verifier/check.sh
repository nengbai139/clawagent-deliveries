#!/usr/bin/env bash
# Independent black-box verifier for the cross-device session board challenge.
# Usage: bash verifier/check.sh
set -uo pipefail

VERIFIER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHALLENGE_ROOT="$(cd "$VERIFIER_DIR/.." && pwd)"
REPORT_DIR="${REPORT_DIR:-$VERIFIER_DIR/reports}"
TMP_DIR="$VERIFIER_DIR/.tmp"
PORT_BASE="${PORT_BASE:-4310}"

rm -rf "$TMP_DIR" "$REPORT_DIR"
mkdir -p "$TMP_DIR" "$REPORT_DIR"

# Reuse locally extracted runtime libraries if a previous run bootstrapped them.
if [ -d "$VERIFIER_DIR/.browser-libs/root/usr/lib" ]; then
  LIB_DIRS="$(find "$VERIFIER_DIR/.browser-libs/root/usr/lib" -mindepth 1 -maxdepth 2 -type d -name '*-linux-gnu' 2>/dev/null | tr '\n' ':')"
  if [ -n "$LIB_DIRS" ]; then
    export LD_LIBRARY_PATH="${LIB_DIRS}${LD_LIBRARY_PATH:-}"
  fi
fi

echo "[verifier] package=challenge"
echo "[verifier] node=$(node -v) npm=$(npm -v)"

cd "$VERIFIER_DIR" || { echo "overall: FAIL"; exit 1; }

if [ ! -d "$VERIFIER_DIR/node_modules/playwright" ]; then
  echo "[verifier] installing verifier dependencies (playwright/acorn)..."
  npm install --no-audit --no-fund || { echo "overall: FAIL"; exit 1; }
fi

chromium_ready() {
  node -e "import('playwright').then(async ({ chromium }) => { const b = await chromium.launch({ headless: true }); await b.close(); }).catch((err) => { console.error(err.message.split('\n')[0]); process.exit(1); })"
}

if ! chromium_ready >/dev/null 2>&1; then
  echo "[verifier] chromium not ready for playwright; installing browser..."
  npx playwright install chromium || { echo "overall: FAIL"; exit 1; }
fi

if ! chromium_ready >/dev/null 2>&1; then
  # Sandboxes without root often miss a few shared libraries required by chromium
  # (libatk/libgbm/libasound/...). Extract them locally with dpkg-deb; no root needed.
  LIBS_DIR="$VERIFIER_DIR/.browser-libs"
  if command -v apt-get >/dev/null 2>&1 && command -v dpkg-deb >/dev/null 2>&1; then
    echo "[verifier] chromium missing system libraries; fetching local runtime libs into .browser-libs..."
    mkdir -p "$LIBS_DIR/pkg" "$LIBS_DIR/root"
    (
      cd "$LIBS_DIR/pkg" || exit 1
      for pkg in \
        libatk1.0-0t64 libatk1.0-0 libatspi2.0-0t64 libatspi2.0-0 \
        libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libxrender1 libxi6 \
        libgbm1 libasound2t64 libasound2 libxext6 libxshmfence1 libxkbcommon0; do
        apt-get download "$pkg" >/dev/null 2>&1 || true
      done
    )
    for deb in "$LIBS_DIR"/pkg/*.deb; do
      [ -f "$deb" ] && dpkg-deb -x "$deb" "$LIBS_DIR/root" >/dev/null 2>&1
    done
    LIB_DIRS="$(find "$LIBS_DIR/root/usr/lib" -mindepth 1 -maxdepth 2 -type d -name '*-linux-gnu' 2>/dev/null | tr '\n' ':')"
    if [ -n "$LIB_DIRS" ]; then
      export LD_LIBRARY_PATH="${LIB_DIRS}${LD_LIBRARY_PATH:-}"
    fi
  fi
fi

if ! chromium_ready; then
  echo "[verifier] unable to launch chromium (missing shared libraries and apt-get fallback failed)"
  echo "overall: FAIL"
  exit 1
fi

install_deps() {
  local dir="$1"
  if [ -f "$dir/package-lock.json" ]; then
    (cd "$dir" && npm ci --no-audit --no-fund)
  else
    (cd "$dir" && npm install --no-audit --no-fund)
  fi
}

prepare_app() {
  local dir="$1"
  local label="$2"
  [ -d "$dir/node_modules" ] || install_deps "$dir" || return 1
  echo "[verifier] building $label..."
  (cd "$dir" && npm run build) || return 1
}

copy_reference_base() {
  local dst="$1"
  mkdir -p "$dst"
  local item
  for item in package.json vite.config.js index.html .env.example server.js README.md scripts src seed; do
    cp -a "$CHALLENGE_ROOT/reference/$item" "$dst/"
  done
  ln -s "$CHALLENGE_ROOT/reference/node_modules" "$dst/node_modules"
}

prepare_variant() {
  local name="$1"
  local dst="$TMP_DIR/$name"
  copy_reference_base "$dst" || return 1
  if [ -d "$VERIFIER_DIR/variants/$name" ]; then
    cp -a "$VERIFIER_DIR/variants/$name/." "$dst/"
  fi
  echo "[verifier] building variant $name..."
  (cd "$dst" && npm run build) || return 1
}

# 1) Package-level checks (criterion 1 + 5 + static config scan)
echo ""
echo "=== case: package ==="
node "$VERIFIER_DIR/assertions.js" --package "$CHALLENGE_ROOT" --json "$REPORT_DIR/package.json"
echo "exit_code=$?"

# 2) Build reference once; other variants reuse its node_modules.
prepare_app "$CHALLENGE_ROOT/reference" "reference"
prepare_app "$CHALLENGE_ROOT/workspace" "workspace"
prepare_variant "alt-correct"
prepare_variant "no-responsive"

# 3) hardcoded-seed variant: reference server with SEED_DIR env support removed.
HC_DIR="$TMP_DIR/hardcoded-seed"
copy_reference_base "$HC_DIR"
node -e '
const fs = require("fs");
const file = process.argv[1];
const before = fs.readFileSync(file, "utf8");
const after = before.replace("env.SEED_DIR || \x27seed\x27", "\x27seed\x27");
if (after === before) { console.error("failed to patch SEED_DIR in hardcoded-seed variant"); process.exit(1); }
fs.writeFileSync(file, after);
' "$HC_DIR/server.js" || echo "[verifier] WARN: failed to build hardcoded-seed patch"
if [ -d "$CHALLENGE_ROOT/reference/dist" ]; then
  cp -a "$CHALLENGE_ROOT/reference/dist" "$HC_DIR/dist"
fi

run_case() {
  local name="$1"
  local dir="$2"
  local port="$3"
  echo ""
  echo "=== case: $name (port $port) ==="
  node "$VERIFIER_DIR/assertions.js" --app "$dir" --label "$name" --port "$port" --json "$REPORT_DIR/$name.json"
  echo "exit_code=$?"
}

run_case "reference" "$CHALLENGE_ROOT/reference" "$PORT_BASE"
run_case "alt-correct" "$TMP_DIR/alt-correct" "$((PORT_BASE + 10))"
run_case "workspace" "$CHALLENGE_ROOT/workspace" "$((PORT_BASE + 20))"
run_case "no-responsive" "$TMP_DIR/no-responsive" "$((PORT_BASE + 30))"
run_case "hardcoded-seed" "$HC_DIR" "$((PORT_BASE + 40))"

echo ""
echo "=== matrix summary ==="
node "$VERIFIER_DIR/summarize.mjs" "$REPORT_DIR"
status=$?
exit "$status"
