#!/usr/bin/env bash
# 把某个参考解 / 备选解 / 变异体覆盖到 workspace 副本上。
#
# 用法：
#   bash apply.sh <variant> [workspace_dir]
#   bash apply.sh --list
#
# variant:
#   reference                参考解（事务 + 条件扣减 + 条带锁幂等）
#   alt1                     备选解 A（SELECT ... FOR UPDATE + 唯一索引兜底；前端改为重新拉取列表）
#   alt2                     备选解 B（先插订单占幂等键 + 条件扣减；前端用 AbortSignal.timeout）
#   mutant-backend-only      只修后端（应判失败）
#   mutant-frontend-only     只修前端（应判失败）
#   mutant-no-idempotency    无幂等键处理（应判失败）
#   mutant-no-tx             无事务且无 remark 校验（应判失败）
#   mutant-stub              下单接口返回硬编码响应（规避测试，应判失败）
#
# 默认 workspace_dir 为 ../workspace（相对本脚本）。workspace 受 git 跟踪，可用
# `git checkout -- b5-defect-repair/workspace` 恢复初始缺陷版本。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VARIANTS_DIR="$SCRIPT_DIR/variants"

if [ "${1:-}" = "--list" ]; then
  (cd "$VARIANTS_DIR" && find . -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort)
  exit 0
fi

variant="${1:-}"
if [ -z "$variant" ]; then
  echo "usage: bash apply.sh <variant> [workspace_dir]" >&2
  echo "       bash apply.sh --list" >&2
  exit 2
fi
ws="${2:-$SCRIPT_DIR/../workspace}"
src="$VARIANTS_DIR/$variant"

if [ ! -d "$src" ]; then
  echo "unknown variant: $variant (use --list)" >&2
  exit 2
fi
if [ ! -d "$ws" ]; then
  echo "workspace not found: $ws" >&2
  exit 2
fi

if [ -f "$src/MANIFEST" ]; then
  while IFS= read -r line; do
    [ -z "$line" ] && continue
    side="${line%%:*}"
    base="${line#*:}"
    if [ ! -d "$VARIANTS_DIR/$base/$side" ]; then
      echo "manifest refers to missing base: $base/$side" >&2
      exit 2
    fi
    cp -R "$VARIANTS_DIR/$base/$side/." "$ws/$side/"
  done < "$src/MANIFEST"
fi

for side in backend frontend; do
  if [ -d "$src/$side" ]; then
    cp -R "$src/$side/." "$ws/$side/"
  fi
done
echo "applied variant '$variant' to $ws"
