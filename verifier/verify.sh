#!/usr/bin/env bash
# 订单 18911 ·「Go 微服务·重构迁移」verifier 入口。
#
# 用法：
#   cd verifier && bash verify.sh
#
# 逐条运行 8 个 CHECK（Go test，单个测试函数独立进程），全部 PASS 时打印
# `8 PASS` 与 `ALL CHECKS PASSED` 并以 0 退出；任一 FAIL/TIMEOUT 以 1 退出。
#
#   CHECK 1 migrate_up            migrate_up.sql 在全新空库（旧 schema+种子+随机扰动）上的表结构/数据
#   CHECK 2 migrate_down          migrate_down.sql 回滚还原 + up→down→up 可重复
#   CHECK 3 transaction_atomicity 双写事务边界（成功 + 5 种失败/异常场景两库无部分提交）
#   CHECK 4 routing               member_svc / billing_svc 路由契约、字段隔离、未迁移 404
#   CHECK 5 workspace_fails       初始 workspace 必须失败，4 处缺陷动态可复现
#   CHECK 6 reference_passes      参考解 3 个模块 go test ./... + 候选评分器 6/6 PASS
#   CHECK 7 migration_perf        20,000 行 × 5 轮，中位耗时 ≤ 5 秒
#   CHECK 8 service_stability     3 轮启动稳定 + 100 请求首轮 5xx ≤ 5%、重试后零失败
#
# 依赖：Go 1.22+ 在 PATH 中；Go module 依赖 `modernc.org/sqlite v1.29.10`（go.sum 已锁定，
# 首次运行需要 Go 模块缓存或网络）。HTTP 断言使用 Go net/http 客户端，不依赖 curl；
# SQLite 断言使用纯 Go 驱动，不依赖 sqlite3 命令行。
set -uo pipefail
cd "$(dirname "$0")"

if ! command -v go >/dev/null 2>&1; then
  echo "verifier: 未找到 go，请先安装 Go 1.22+ 并加入 PATH" >&2
  exit 2
fi

TIMEOUT_BIN=""
if command -v timeout >/dev/null 2>&1; then
  TIMEOUT_BIN="timeout"
fi

PASS_COUNT=0
FAIL_COUNT=0
TIMEOUT_COUNT=0

echo "== verifier 18911 · Go 微服务·重构迁移 =="
echo "go: $(go version)"

run_check() {
  local idx="$1" fn="$2" label="$3"
  local out status line
  out="$(mktemp)"
  if [ -n "$TIMEOUT_BIN" ]; then
    timeout 300 go test -v -count=1 -run "^${fn}$" . >"$out" 2>&1
  else
    go test -v -count=1 -run "^${fn}$" . >"$out" 2>&1
  fi
  status=$?

  if [ "$status" -eq 0 ] && grep -q -- "--- PASS: ${fn} " "$out"; then
    PASS_COUNT=$((PASS_COUNT + 1))
    line="$(grep -m1 "CHECK ${idx} " "$out" | sed 's/^[[:space:]]*//' || true)"
    echo "CHECK ${idx} ${label}: PASS"
    if [ -n "$line" ]; then
      echo "    ${line}"
    fi
  elif [ "$status" -eq 124 ]; then
    TIMEOUT_COUNT=$((TIMEOUT_COUNT + 1))
    echo "CHECK ${idx} ${label}: TIMEOUT"
    sed 's/^/    /' "$out"
  else
    FAIL_COUNT=$((FAIL_COUNT + 1))
    echo "CHECK ${idx} ${label}: FAIL"
    sed 's/^/    /' "$out"
  fi
  rm -f "$out"
}

run_check 1 TestCheck1_MigrateUp           migrate_up
run_check 2 TestCheck2_MigrateDown         migrate_down
run_check 3 TestCheck3_TransactionAtomicity transaction_atomicity
run_check 4 TestCheck4_Routing             routing
run_check 5 TestCheck5_WorkspaceFails      workspace_fails
run_check 6 TestCheck6_ReferencePasses     reference_passes
run_check 7 TestCheck7_MigrationPerf       migration_perf
run_check 8 TestCheck8_ServiceStability    service_stability

echo "------------------------------------------------------------"
echo "${PASS_COUNT} PASS, ${FAIL_COUNT} FAIL, ${TIMEOUT_COUNT} TIMEOUT"
if [ "$PASS_COUNT" -eq 8 ] && [ "$FAIL_COUNT" -eq 0 ] && [ "$TIMEOUT_COUNT" -eq 0 ]; then
  echo "ALL CHECKS PASSED"
  exit 0
fi
echo "CHECKS FAILED"
exit 1
