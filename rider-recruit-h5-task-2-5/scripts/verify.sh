#!/usr/bin/env bash
# 一条命令跑全部验证（干净机器上：docker compose up 之后）。
#
# 用法：
#   ./scripts/verify.sh              # 全套（mock 契约测试 + 构建 + E2E + 小程序构建）
#   ./scripts/verify.sh --fast       # 跳过 E2E 与小程序构建（不装浏览器时）
#   ./scripts/verify.sh --no-mini    # 跳过小程序构建
#
# ⚠️ 浏览器依赖：E2E 需要 `npx playwright install chromium` 跑过一次。
# ⚠️ 小程序依赖：`cd miniprogram && npm install` 跑过一次（首次较慢）。
set -euo pipefail
cd "$(dirname "$0")/.."

FAST=0
SKIP_MINI=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    --no-mini) SKIP_MINI=1 ;;
    *) echo "不认识的选项：$arg"; exit 2 ;;
  esac
done

echo "=== 1/4 mock 服务契约测试（pytest）==="
python3 -m pytest mock/test_mock.py -q

echo
echo "=== 2/4 前端类型检查 + 生产构建（tsc + vite build）==="
cd web
npm run build
cd ..

if [ "$FAST" = "1" ]; then
  echo
  echo "=== 跳过 E2E 与小程序构建（--fast）==="
  exit 0
fi

echo
echo "=== 3/4 端到端测试（Playwright，含 4G 首屏与三种宽度截图）==="
cd web
npx playwright test
cd ..

if [ "$SKIP_MINI" = "0" ]; then
  echo
  echo "=== 4/4 微信小程序构建（Taro → weapp）==="
  cd miniprogram
  npm run build:weapp
  test -f dist/app.json && echo "小程序产物：miniprogram/dist/app.json 已生成"
  cd ..
fi

echo
echo "全部验证通过。截图见 docs/screenshots/。"
