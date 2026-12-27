#!/usr/bin/env bash
# Boot the vulnerable/patched module in a disposable QEMU x86_64 guest.
# Validates host architecture, memory (>=8GB), disk (>=12GB) before booting.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KERNEL_SRC="${KERNEL_SRC:-/usr/src/linux-6.6}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build}"
INITRAMFS="$BUILD_DIR/initramfs.cpio.gz"
MIN_MEM_KB=$((8 * 1024 * 1024))      # 8 GB
MIN_DISK_KB=$((12 * 1024 * 1024))    # 12 GB

log() { echo "[qemu] $*"; }
die() { echo "[qemu] FAIL: $*" >&2; exit 1; }

# 1. Architecture check.
[ "$(uname -m)" = "x86_64" ] || die "QEMU target requires x86_64 host, got $(uname -m)"

# 2. Memory check (>= 8 GB).
MEM_KB="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)"
[ "${MEM_KB:-0}" -ge "$MIN_MEM_KB" ] \
    || die "need >= 8 GB RAM, found $((MEM_KB / 1024)) MB"

# 3. Disk check (>= 12 GB free on build filesystem).
mkdir -p "$BUILD_DIR"
DISK_KB="$(df -Pk "$BUILD_DIR" | awk 'NR==2 {print $4}')"
[ "${DISK_KB:-0}" -ge "$MIN_DISK_KB" ] \
    || die "need >= 12 GB free disk, found $((DISK_KB / 1024)) MB"

# 4. Required build artifacts.
[ -f "$BUILD_DIR/vuln_mod.ko" ] || die "missing $BUILD_DIR/vuln_mod.ko; run env/build.sh first"
[ -x "$BUILD_DIR/exploit_poc" ] || die "missing $BUILD_DIR/exploit_poc; run env/build.sh first"
BZIMAGE="${KERNEL_SRC}/arch/x86/boot/bzImage"
[ -f "$BZIMAGE" ] || die "missing kernel image $BZIMAGE (build kernel first)"

command -v qemu-system-x86_64 >/dev/null 2>&1 || die "qemu-system-x86_64 not found"
BUSYBOX="$(command -v busybox || true)"
[ -n "$BUSYBOX" ] || die "busybox not found (apt install busybox-static)"

# 5. Build initramfs.
WORK="$BUILD_DIR/initramfs"
rm -rf "$WORK"
mkdir -p "$WORK"/{bin,sbin,dev,proc,sys}
cp "$BUSYBOX" "$WORK/bin/busybox"
for applet in sh mount insmod rmmod poweroff ls cat echo sleep date seq sort sed awk grep; do
    ln -sf busybox "$WORK/bin/$applet"
done
cp "$BUILD_DIR/vuln_mod.ko" "$WORK/vuln_mod.ko"
cp "$BUILD_DIR/exploit_poc" "$WORK/exploit_poc"
cp "$ROOT/tests/verify_fix.sh" "$WORK/verify_fix.sh"
chmod +x "$WORK/exploit_poc" "$WORK/verify_fix.sh"

cat > "$WORK/init" <<'INIT'
#!/bin/sh
export PATH=/bin:/sbin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev 2>/dev/null || true
insmod /vuln_mod.ko || { echo "FAIL: insmod vuln_mod.ko"; poweroff -f; }
export EXPLOIT_POC=/exploit_poc
/verify_fix.sh
rc=$?
echo "GUEST VERIFY EXIT CODE: $rc"
poweroff -f
INIT
chmod +x "$WORK/init"

( cd "$WORK" && find . -print0 | cpio --null -ov --format=newc 2>/dev/null | gzip -9 > "$INITRAMFS" )

log "initramfs ready: $INITRAMFS"
log "booting QEMU (console=ttyS0)"
exec qemu-system-x86_64 \
    -m 1024 \
    -smp 2 \
    -nographic \
    -no-reboot \
    -kernel "$BZIMAGE" \
    -initrd "$INITRAMFS" \
    -append "console=ttyS0 panic=-1 rdinit=/init quiet"
