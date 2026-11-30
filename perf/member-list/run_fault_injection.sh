#!/usr/bin/env bash
# 订单 2963 · 故障注入：把 P95 门槛从 1000ms 改成 1ms，验证 k6 以非零码退出。
#
# 用法（与正式轮同样的环境变量）：
#   BASE_URL=http://127.0.0.1:18090 TEST_ACCOUNT=perf-bot TEST_PASSWORD=perf-bot-local \
#   bash perf/member-list/run_fault_injection.sh
#
# 预期：k6 退出码非零（通常 99），控制台出现 "thresholds ... have been crossed"。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "${REPO_ROOT}"

K6_BIN="${K6_BIN:-k6}"
STAGE_PLAN="${STAGE_PLAN:-30s:10}"
THINK_TIME_S="${THINK_TIME_S:-1}"
LOG_FILE="${LOG_FILE:-perf/member-list/results/member-list-fault-injection.log}"
BROKEN_JS="${BROKEN_JS:-/tmp/member-list-fail-threshold.js}"
mkdir -p /tmp/member-list-fault-run

if [[ -z "${BASE_URL:-}" ]]; then
  echo "缺少环境变量 BASE_URL" >&2
  exit 2
fi

# 只把阈值表达式改小，脚本其它部分不动
sed 's/p(95)<1000/p(95)<1/g' perf/member-list/member-space-members.k6.js > "${BROKEN_JS}"
echo "已生成故障注入副本：${BROKEN_JS}（p(95)<1000 → p(95)<1）"

{
  echo "# 故障注入运行记录（订单 2963）"
  echo "# 命令：BASE_URL=${BASE_URL} RUN_MODE=${RUN_MODE:-test_env} STAGE_PLAN=${STAGE_PLAN} \\"
  echo "#       ${K6_BIN} run ${BROKEN_JS}"
  echo "# 生成时间(UTC)：$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo
} > "${LOG_FILE}"

"${K6_BIN}" run \
  --out "json=/tmp/member-list-fault-raw.jsonl" \
  --system-tags=status,method,url,error,error_code,scenario,expected_response \
  -e "BASE_URL=${BASE_URL}" \
  -e "RUN_MODE=${RUN_MODE:-test_env}" \
  -e "STAGE_PLAN=${STAGE_PLAN}" \
  -e "THINK_TIME_S=${THINK_TIME_S}" \
  -e "OUTPUT_DIR=/tmp/member-list-fault-run" \
  ${TEST_TOKEN:+-e "TEST_TOKEN=${TEST_TOKEN}"} \
  ${TEST_ACCOUNT:+-e "TEST_ACCOUNT=${TEST_ACCOUNT}"} \
  ${TEST_PASSWORD:+-e "TEST_PASSWORD=${TEST_PASSWORD}"} \
  "${BROKEN_JS}" 2>&1 | tee -a "${LOG_FILE}"
RC=${PIPESTATUS[0]}

{
  echo
  echo "# k6 退出码：${RC}（期望非零）"
} >> "${LOG_FILE}"

echo "k6 退出码：${RC}（期望非零）"
exit "${RC}"
