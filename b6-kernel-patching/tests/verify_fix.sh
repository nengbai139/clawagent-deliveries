#!/bin/sh
# Verify the patched module blocks the out-of-bounds lookup.
#
# Two modes:
#   - Guest mode (/dev/vuln_mod exists): run PoC 5 times, require every run to
#     return EINVAL (-22) without crashing, plus one valid-index smoke check.
#   - Host mode (/dev/vuln_mod missing): boot the QEMU guest which runs this
#     same script in guest mode (delegates to env/launch_qemu.sh).
#
# Thresholds are fixed here on purpose so a reviewer can run this script
# independently: RUNS=5, expected errno=EINVAL.
set -eu

RUNS="${RUNS:-5}"
OUT_OF_RANGE_INDEX="${OUT_OF_RANGE_INDEX:-20}"   # MAX_ENTRIES(16) + 4
VALID_INDEX="${VALID_INDEX:-1}"
POCO="${EXPLOIT_POC:-./exploit_poc}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ ! -e /dev/vuln_mod ]; then
    echo "[verify_fix] /dev/vuln_mod not present on host; delegating to QEMU guest"
    exec bash "$ROOT/env/launch_qemu.sh"
fi

[ -x "$POCO" ] || { echo "FAIL: PoC not executable: $POCO" >&2; exit 1; }

now_ms() {
    # busybox date 不支持 %N ⇒ 回退到秒级时钟（仍能给出耗时与中位数）。
    ns="$(date +%s%N)"
    case "$ns" in
        *[!0-9]*|"") echo $(( $(date +%s) * 1000 )) ;;
        *) echo $(( ns / 1000000 )) ;;
    esac
}

times=""
pass=0
for i in $(seq 1 "$RUNS"); do
    start_ms="$(now_ms)"
    set +e
    out="$("$POCO" oob "$OUT_OF_RANGE_INDEX" 2>&1)"
    rc=$?
    set -e
    end_ms="$(now_ms)"
    elapsed_ms=$(( end_ms - start_ms ))
    times="$times $elapsed_ms"

    if [ "$rc" -eq 0 ] && printf '%s\n' "$out" | grep -q 'BLOCKED:.*EINVAL'; then
        pass=$((pass + 1))
        echo "[verify_fix] run $i/$RUNS PASS (${elapsed_ms}ms): $out"
    elif [ "$rc" -eq 2 ]; then
        echo "FAIL: run $i/$RUNS read out-of-bounds (vulnerable): $out" >&2
        exit 1
    elif [ "$rc" -ge 128 ]; then
        echo "FAIL: run $i/$RUNS crashed (signal $((rc - 128))): $out" >&2
        exit 1
    else
        echo "FAIL: run $i/$RUNS unexpected rc=$rc: $out" >&2
        exit 1
    fi
done

# Valid index must still succeed (detects a patch that disables lookups).
set +e
valid_out="$("$POCO" valid "$VALID_INDEX" 2>&1)"
valid_rc=$?
set -e
if [ "$valid_rc" -ne 0 ] || ! printf '%s\n' "$valid_out" | grep -q '^OK:'; then
    echo "FAIL: valid index $VALID_INDEX lookup failed (rc=$valid_rc): $valid_out" >&2
    exit 1
fi
echo "[verify_fix] valid index smoke PASS: $valid_out"

# Median of the 5 runs (sorted, middle element; RUNS is odd by design).
median_ms="$(printf '%s\n' $times | sort -n | sed -n "$(( (RUNS + 1) / 2 ))p")"

if [ "$pass" -ne "$RUNS" ]; then
    echo "FAIL: only $pass/$RUNS runs returned EINVAL" >&2
    exit 1
fi

echo "PATCH VERIFIED: PoC blocked with -EINVAL (runs=$RUNS, pass=$pass, median_ms=$median_ms)"
