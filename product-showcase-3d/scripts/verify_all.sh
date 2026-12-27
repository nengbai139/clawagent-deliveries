#!/bin/sh
# 零安装一键自检：只依赖 python3 标准库与 node（不需要 pip install / npm install）。
# 用法：sh scripts/verify_all.sh            （在 product-showcase-3d/ 目录下）
#       sh scripts/verify_all.sh --port 0   （参数透传给 verify_delivery.py）
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

echo "=== [1/4] verify_delivery.py (Python stdlib only, 8 assertions) ==="
python3 scripts/verify_delivery.py "$@"

echo "=== [2/4] check_config_single_source.py (single source of truth) ==="
python3 scripts/check_config_single_source.py

echo "=== [3/4] node --test scripts/test_logic.mjs (12 logic tests) ==="
node --test scripts/test_logic.mjs

echo "=== [4/4] node scripts/smoke_standalone.mjs (standalone stub DOM) ==="
node scripts/smoke_standalone.mjs

echo "ALL ZERO-INSTALL CHECKS PASSED"
