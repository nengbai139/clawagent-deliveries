# 会员列表 k6 压测脚本（订单 2963）

本目录是【S4-PERF-002】会员空间平台 · k6 压测脚本（会员列表、筛选与搜索）的交付物。

**完整的运行说明、验收标准逐条对应与真实运行输出见 [`docs/orders/2963.md`](../../docs/orders/2963.md)。**

| 文件 | 作用 |
|---|---|
| `member-space-members.k6.js` | k6 入口：4 类请求、负载阶段、阈值、setup 校验、handleSummary 汇总 |
| `member_list_server.py` | 本地部署的**测试环境服务**（FastAPI，同契约，读虚构种子） |
| `member_list_stub.py` | **接口桩（mock）**：只用标准库，供脚本自测/故障注入 |
| `members.seed.json` | 500 条虚构会员种子（`generate_seed.py` 生成，固定随机种子） |
| `generate_seed.py` | 种子数据生成器 |
| `run_member_list.sh` | 运行包装器：跑 k6 → 逐请求 JSONL → 写回真实退出码 → 出报告 |
| `run_fault_injection.sh` | 故障注入：把 P95 门槛改成 1ms，验证 k6 非零退出 |
| `collect_metrics.py` | k6 原生输出 → `member-list-metrics.jsonl`（逐请求、脱敏） |
| `make_report.py` | 生成 `member-list-report.md`（汇总表 + 校验值） |
| `results/` | 一次正式运行的结果文件（汇总 JSON / 逐请求 JSONL / 报告 / 运行日志） |

快速开始（冒烟，30 秒内）：

```bash
python3 perf/member-list/member_list_stub.py --port 18081 &
BASE_URL=http://127.0.0.1:18081 TEST_TOKEN=local RUN_MODE=mock \
STAGE_PLAN=20s:10 THINK_TIME_S=1 OUTPUT_DIR=/tmp/smoke \
bash perf/member-list/run_member_list.sh
```
