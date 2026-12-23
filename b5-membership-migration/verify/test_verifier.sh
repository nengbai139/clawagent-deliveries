#!/usr/bin/env bash
# verifier 自检：
#   good        -> ALL CHECKS PASSED
#   bad-no-unique -> FAIL（migration-up）
#   bad-no-lock   -> FAIL（concurrent-lock）
#   equivalent    -> ALL CHECKS PASSED（等价正确实现可通过）
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECK="$ROOT/verify/check.sh"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/b5-variants.XXXXXX")"
cleanup() {
    rm -rf "$TMP_ROOT"
}
trap cleanup EXIT INT TERM

make_variant() {
    local name="$1"
    local overlay="$2"
    local dir="$TMP_ROOT/$name"
    mkdir -p "$dir"
    cp -R "$ROOT/solution/db" "$ROOT/solution/src" "$ROOT/solution/scripts" \
        "$ROOT/solution/package.json" "$ROOT/solution/index.html" \
        "$ROOT/solution/vite.config.js" "$dir/"
    ln -s "$ROOT/solution/node_modules" "$dir/node_modules"
    if [ -n "$overlay" ]; then
        for f in "$overlay"/*; do
            base="$(basename "$f")"
            case "$base" in
                *.sql) cp "$f" "$dir/db/$base" ;;
                deduct.js|api.js) cp "$f" "$dir/src/$base" ;;
            esac
        done
    fi
    echo "$dir"
}

run_case() {
    local label="$1" dir="$2" expect="$3" expect_fail_check="${4:-}"
    local out="$TMP_ROOT/${label}.out"
    local rc=0
    SOLUTION_DIR="$dir" VERIFY_PORT=3120 STARTER_PORT=3121 \
        bash "$CHECK" >"$out" 2>&1 || rc=$?
    local ok=true
    if [ "$expect" = "pass" ]; then
        if [ "$rc" -ne 0 ] || ! grep -q "ALL CHECKS PASSED" "$out"; then
            ok=false
        fi
    else
        if [ "$rc" -eq 0 ]; then
            ok=false
        fi
        if [ -n "$expect_fail_check" ] && ! grep -q "^\[FAIL\] ${expect_fail_check}" "$out"; then
            ok=false
        fi
    fi
    if [ "$ok" = true ]; then
        echo "[PASS] verifier-${label}"
        return 0
    fi
    echo "[FAIL] verifier-${label}"
    sed 's/^/    /' "$out" | tail -n 30
    return 1
}

if [ ! -d "$ROOT/solution/node_modules" ]; then
    (cd "$ROOT/solution" && npm ci --no-audit --no-fund >/dev/null 2>&1)
fi

fail=0
run_case good "$ROOT/solution" pass || fail=1
run_case bad-no-unique "$(make_variant bad-no-unique "$ROOT/verify/variants/bad-no-unique")" fail migration-up || fail=1
run_case bad-no-lock "$(make_variant bad-no-lock "$ROOT/verify/variants/bad-no-lock")" fail concurrent-lock || fail=1
run_case equivalent "$(make_variant equivalent "$ROOT/verify/variants/equivalent")" pass || fail=1

if [ "$fail" -eq 0 ]; then
    echo "VERIFIER SELF-TEST PASSED"
    exit 0
fi
echo "VERIFIER SELF-TEST FAILED"
exit 1
