#!/usr/bin/env bash
# Build vulnerable module + user-space PoC, validating toolchain versions.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KERNEL_SRC="${KERNEL_SRC:-/usr/src/linux-6.6}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build}"
REQUIRED_CLANG_MAJOR="${REQUIRED_CLANG_MAJOR:-16}"

log() { echo "[build] $*"; }
die() { echo "[build] FAIL: $*" >&2; exit 1; }

# Host architecture (QEMU target is x86_64).
if [ "$(uname -m)" != "x86_64" ]; then
    die "host architecture must be x86_64, got $(uname -m)"
fi

# LLVM/Clang version check.
command -v clang >/dev/null 2>&1 || die "clang not found in PATH"
CLANG_LINE="$(clang --version | head -1)"
CLANG_MAJOR="$(printf '%s\n' "$CLANG_LINE" | sed -n 's/.*version \([0-9][0-9]*\)\..*/\1/p')"
[ -n "$CLANG_MAJOR" ] || die "cannot parse clang version from: $CLANG_LINE"
[ "$CLANG_MAJOR" = "$REQUIRED_CLANG_MAJOR" ] \
    || die "need clang ${REQUIRED_CLANG_MAJOR}.x, got: $CLANG_LINE"
log "clang ok: $CLANG_LINE"

# Kernel 6.6 LTS source check.
[ -f "$KERNEL_SRC/Makefile" ] || die "kernel source not found: $KERNEL_SRC (set KERNEL_SRC)"
KVER="$(sed -n 's/^VERSION = //p' "$KERNEL_SRC/Makefile")"
KPATCH="$(sed -n 's/^PATCHLEVEL = //p' "$KERNEL_SRC/Makefile")"
[ "$KVER" = "6" ] && [ "$KPATCH" = "6" ] \
    || die "need Linux 6.6.x source, got ${KVER}.${KPATCH}.x in $KERNEL_SRC"
log "kernel source ok: ${KVER}.${KPATCH}.x ($KERNEL_SRC)"

command -v qemu-system-x86_64 >/dev/null 2>&1 || die "qemu-system-x86_64 not found"
command -v gcc >/dev/null 2>&1 || die "gcc not found"
command -v make >/dev/null 2>&1 || die "make not found"

mkdir -p "$BUILD_DIR"

log "building kernel module"
# Dockerfile 只跑 modules_prepare（未生成 Module.symvers）；外部模块的符号由内核在 insmod 时解析，
# 故允许 modpost 对未导出符号表告警（KBUILD_MODPOST_WARN=1），模块仍会真实编译并链接成 .ko。
make -C "$KERNEL_SRC" M="$ROOT/src" KBUILD_MODPOST_WARN=1 modules
cp -f "$ROOT/src/vuln_mod.ko" "$BUILD_DIR/vuln_mod.ko"

log "building exploit_poc"
gcc -O2 -Wall -Wextra -Werror -static -o "$BUILD_DIR/exploit_poc" "$ROOT/tests/exploit_poc.c"

[ -f "$BUILD_DIR/vuln_mod.ko" ] || die "vuln_mod.ko missing after build"
[ -x "$BUILD_DIR/exploit_poc" ] || die "exploit_poc missing after build"
log "BUILD OK: $BUILD_DIR/vuln_mod.ko, $BUILD_DIR/exploit_poc"
