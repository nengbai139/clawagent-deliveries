#!/usr/bin/env bash
# 订单 2963 · 会员列表 k6 压测运行包装器
#
# 做四件事：
#   1. 校验环境变量（地址、账号/令牌缺失即失败，不兜底）；
#   2. 跑 k6（原生 JSON 输出 + 逐样本落盘），记录真实退出码；
#   3. 把 k6 原生输出整理成逐请求 JSONL，并把真实退出码写回汇总；
#   4. 生成汇总报告。
#
# 用法（示例为冒烟）：
#   BASE_URL=http://127.0.0.1:18080 TEST_TOKEN=local \
#   RUN_MODE=mock STAGE_PLAN=10s:2 \
#   bash perf/member-list/run_member_list.sh
#
# 正式轮（测试环境服务）：
#   BASE_URL=http://127.0.0.1:18080 TEST_ACCOUNT=perf-bot TEST_PASSWORD=perf-bot-local \
#   RUN_MODE=test_env SEED_VERSION=members.seed.v1 \
#   bash perf/member-list/run_member_list.sh
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "${REPO_ROOT}"

K6_BIN="${K6_BIN:-k6}"
OUT_DIR="${OUT_DIR:-${OUTPUT_DIR:-perf/member-list/results}}"
# k6 原生逐样本输出的落盘目录：优先用 tmpfs（/dev/shm），避免共享磁盘写满/回写阻塞
# 把 k6 的事件循环卡住（曾在共享机器上把整轮压测拖成 22 分钟）。
if [[ -z "${RAW_DIR:-}" ]]; then
  for candidate in /dev/shm /tmp; do
    if [[ -d "${candidate}" && -w "${candidate}" ]]; then
      avail_kb="$(df -Pk "${candidate}" | awk 'NR==2 {print $4}')"
      if [[ "${avail_kb}" -ge 1048576 ]]; then   # 至少 1GB 可用
        RAW_DIR="${candidate}"
        break
      fi
    fi
  done
  RAW_DIR="${RAW_DIR:-/tmp}"
fi
RUN_MODE="${RUN_MODE:-test_env}"
STAGE_PLAN="${STAGE_PLAN:-2m:50,2m:100,2m:150,4m:150}"
PAGE_SIZE="${PAGE_SIZE:-20}"
MAX_PAGE="${MAX_PAGE:-20}"
THINK_TIME_S="${THINK_TIME_S:-2}"
SEED_VERSION="${SEED_VERSION:-n/a}"
GIT_COMMIT="${GIT_COMMIT:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"
LOG_FILE="${LOG_FILE:-${OUT_DIR}/member-list-run.log}"
# 兜底：k6 最长跑多久（秒）。防止目标环境无响应时进程无限期挂着
K6_TIMEOUT="${K6_TIMEOUT:-1200}"

SCRIPT="perf/member-list/member-space-members.k6.js"

# ---- 1. 环境校验：缺地址/缺鉴权直接失败 ----
if [[ -z "${BASE_URL:-}" ]]; then
  echo "缺少环境变量 BASE_URL（目标环境地址）" >&2
  exit 2
fi
if [[ -z "${TEST_TOKEN:-}" && -z "${TEST_ACCOUNT:-}" ]]; then
  echo "缺少鉴权信息：需要 TEST_TOKEN，或 TEST_ACCOUNT + TEST_PASSWORD" >&2
  exit 2
fi
if [[ -z "${TEST_TOKEN:-}" && -z "${TEST_PASSWORD:-}" ]]; then
  echo "缺少 TEST_PASSWORD（TEST_ACCOUNT 已设置但没有口令）" >&2
  exit 2
fi
if ! command -v "${K6_BIN}" >/dev/null 2>&1; then
  echo "找不到 k6 可执行文件：${K6_BIN}（可用 K6_BIN=/path/to/k6 指定）" >&2
  exit 2
fi

mkdir -p "${OUT_DIR}"
RAW_JSON="${RAW_DIR}/member-list-raw.jsonl"
SUMMARY_JSON="${OUT_DIR}/member-list-summary.json"
JSONL="${OUT_DIR}/member-list-metrics.jsonl"
REPORT="${OUT_DIR}/member-list-report.md"

K6_VERSION="$("${K6_BIN}" version 2>/dev/null || echo unknown)"
RUN_ID="${RUN_ID:-run-$(date -u +%Y%m%dT%H%M%SZ)}"
STARTED_AT_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "== 运行参数 =="
echo "BASE_URL=${BASE_URL}"
echo "RUN_MODE=${RUN_MODE}  STAGE_PLAN=${STAGE_PLAN}  THINK_TIME_S=${THINK_TIME_S}"
echo "PAGE_SIZE=${PAGE_SIZE}  MAX_PAGE=${MAX_PAGE}  SEED_VERSION=${SEED_VERSION}"
echo "GIT_COMMIT=${GIT_COMMIT}"

RUN_CMD="k6 run --out json=\"\${RAW_DIR}/member-list-raw.jsonl\" --system-tags=status,method,url,error,error_code,scenario,expected_response -e BASE_URL='${BASE_URL}' -e RUN_MODE='${RUN_MODE}' -e STAGE_PLAN='${STAGE_PLAN}' -e PAGE_SIZE='${PAGE_SIZE}' -e MAX_PAGE='${MAX_PAGE}' -e THINK_TIME_S='${THINK_TIME_S}' -e SEED_VERSION='${SEED_VERSION}' -e GIT_COMMIT='${GIT_COMMIT}' -e K6_VERSION='${K6_VERSION}' -e RUN_ID='${RUN_ID}' -e OUTPUT_DIR='${OUT_DIR}' ${SCRIPT}"

echo "== 运行 k6 =="
echo "（实际使用 k6 可执行文件：${K6_BIN}；k6 版本：${K6_VERSION}）"
echo "${RUN_CMD}"

# 运行记录（参数 + k6 原始输出 + 退出码）都写进 LOG_FILE，便于复核
{
  echo "# 订单 2963 · 会员列表压测运行记录"
  echo "# BASE_URL=${BASE_URL}"
  echo "# RUN_MODE=${RUN_MODE}  STAGE_PLAN=${STAGE_PLAN}  THINK_TIME_S=${THINK_TIME_S}"
  echo "# PAGE_SIZE=${PAGE_SIZE}  MAX_PAGE=${MAX_PAGE}  SEED_VERSION=${SEED_VERSION}"
  echo "# GIT_COMMIT=${GIT_COMMIT}  K6_VERSION=${K6_VERSION}  RUN_ID=${RUN_ID}"
  echo "# 命令：${RUN_CMD}"
  echo "# 开始时间(UTC)：${STARTED_AT_UTC}"
  echo
} > "${LOG_FILE}"

timeout --signal=INT "${K6_TIMEOUT}" "${K6_BIN}" run \
  --out "json=${RAW_JSON}" \
  --system-tags=status,method,url,error,error_code,scenario,expected_response \
  -e "BASE_URL=${BASE_URL}" \
  -e "RUN_MODE=${RUN_MODE}" \
  -e "STAGE_PLAN=${STAGE_PLAN}" \
  -e "PAGE_SIZE=${PAGE_SIZE}" \
  -e "MAX_PAGE=${MAX_PAGE}" \
  -e "THINK_TIME_S=${THINK_TIME_S}" \
  -e "SEED_VERSION=${SEED_VERSION}" \
  -e "GIT_COMMIT=${GIT_COMMIT}" \
  -e "K6_VERSION=${K6_VERSION}" \
  -e "RUN_ID=${RUN_ID}" \
  -e "OUTPUT_DIR=${OUT_DIR}" \
  ${TEST_TOKEN:+-e "TEST_TOKEN=${TEST_TOKEN}"} \
  ${TEST_ACCOUNT:+-e "TEST_ACCOUNT=${TEST_ACCOUNT}"} \
  ${TEST_PASSWORD:+-e "TEST_PASSWORD=${TEST_PASSWORD}"} \
  "${SCRIPT}" 2>&1 | tee -a "${LOG_FILE}"
RC=${PIPESTATUS[0]}
ENDED_AT_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "k6 退出码：${RC}"
{
  echo
  echo "# 结束时间(UTC)：${ENDED_AT_UTC}"
  echo "# k6 退出码：${RC}"
} >> "${LOG_FILE}"

if [[ ! -f "${SUMMARY_JSON}" ]]; then
  echo "!! 没有产出汇总文件 ${SUMMARY_JSON}（k6 未跑到 handleSummary 或被中断）⇒ 本轮作废" >&2
  exit 3
fi

# ---- 3. 逐请求 JSONL + 真实退出码写回汇总 ----
python3 perf/member-list/collect_metrics.py --raw "${RAW_JSON}" --out "${JSONL}"

python3 - "${SUMMARY_JSON}" "${RC}" "${STARTED_AT_UTC}" "${ENDED_AT_UTC}" <<'PY'
import json, sys
summary_path, rc = sys.argv[1], int(sys.argv[2])
started_at, ended_at = sys.argv[3], sys.argv[4]
with open(summary_path, encoding="utf-8") as fh:
    summary = json.load(fh)
summary["exit_code"] = rc
summary["exit_code_source"] = "运行包装器记录的真实 shell 退出码"
summary["pass"] = (rc == 0)
summary["started_at_utc"] = started_at
summary["finished_at_utc"] = ended_at
with open(summary_path, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
print("汇总已写回真实退出码：%d（起 %s / 止 %s）" % (rc, started_at, ended_at))
PY

python3 perf/member-list/make_report.py \
  --summary "${SUMMARY_JSON}" \
  --jsonl "${JSONL}" \
  --out "${REPORT}" \
  --command "${RUN_CMD}"

echo "== 结果文件 =="
ls -la "${SUMMARY_JSON}" "${JSONL}" "${REPORT}" "${LOG_FILE}"
echo "exit=${RC}"
exit "${RC}"
