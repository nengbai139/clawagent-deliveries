# 会员列表压测汇总报告（订单 2963）

| 项 | 值 |
|---|---|
| 任务 | 【S4-PERF-002】会员空间平台 · k6 压测脚本：会员列表、筛选与搜索 |
| run_id | `run-20261130T135401Z` |
| 环境标识 | test_env（测试环境服务；本单在本地部署同契约服务执行，详见 docs/orders/2963.md） |
| 目标 | `member list read API（http://<redacted-host>/api/crm/members）` |
| 开始时间(UTC) | `2026-11-30T13:54:01Z` |
| 结束时间(UTC) | `2026-11-30T14:04:07Z` |
| k6 版本 | `k6 v0.54.0 (commit/baba871c8a, go1.23.1, linux/arm64)` |
| 代码版本 | `61dda98` |
| 种子版本 | `members.seed.v1` |
| 负载阶段 | `2m:50,2m:100,2m:150,4m:150` |
| 页大小 / 最大页码 | 20 / 20 |
| 退出码 | `0` |
| 总体结论 | **pass** |

## 1. 分组统计

| 请求类型 | 样本数 | P95(ms) | 错误数 | 错误率 | 阈值 | 结论 |
|---|---|---|---|---|---|---|
| 总体 | 50498 | 1.6639249999999994 | 0 | 0 | p(95)<1000ms 且 rate<0.005 | PASS |
| default_list | 12623 | 1.925 | 0 | 0 | p(95)<1000ms 且 rate<0.005 | PASS |
| filter_industry_lifecycle | 12623 | 1.646 | 0 | 0 | p(95)<1000ms 且 rate<0.005 | PASS |
| search_enterprise_name | 12623 | 1.437 | 0 | 0 | p(95)<1000ms 且 rate<0.005 | PASS |
| search_contact_name | 12623 | 1.478 | 0 | 0 | p(95)<1000ms 且 rate<0.005 | PASS |

> 口径：P95 取 k6 `http_req_duration` 的 `p(95)`（总体及四类标签分别统计）；
> 错误率取 `http_req_failed` 的 rate（失败请求数 ÷ 总请求数），预期状态固定为 200；
> P95 严格 `<1000ms`、错误率严格 `<0.5%`，等于阈值即失败。

## 2. 阈值判定

| 指标 | 阈值 | 结论 |
|---|---|---|
| http_req_duration | `p(95)<1000` | pass |
| http_req_failed | `rate<0.005` | pass |
| http_req_duration{request_type:default_list} | `p(95)<1000` | pass |
| http_req_failed{request_type:default_list} | `rate<0.005` | pass |
| http_req_duration{request_type:filter_industry_lifecycle} | `p(95)<1000` | pass |
| http_req_failed{request_type:filter_industry_lifecycle} | `rate<0.005` | pass |
| http_req_duration{request_type:search_enterprise_name} | `p(95)<1000` | pass |
| http_req_failed{request_type:search_enterprise_name} | `rate<0.005` | pass |
| http_req_duration{request_type:search_contact_name} | `p(95)<1000` | pass |
| http_req_failed{request_type:search_contact_name} | `rate<0.005` | pass |

## 3. 运行命令

```bash
k6 run --out json="${RAW_DIR}/member-list-raw.jsonl" --system-tags=status,method,url,error,error_code,scenario,expected_response -e BASE_URL='http://127.0.0.1:18090' -e RUN_MODE='test_env' -e STAGE_PLAN='2m:50,2m:100,2m:150,4m:150' -e PAGE_SIZE='20' -e MAX_PAGE='20' -e THINK_TIME_S='5' -e SEED_VERSION='members.seed.v1' -e GIT_COMMIT='61dda98' -e K6_VERSION='k6 v0.54.0 (commit/baba871c8a, go1.23.1, linux/arm64)' -e RUN_ID='run-20261130T135401Z' -e OUTPUT_DIR='perf/member-list/results' perf/member-list/member-space-members.k6.js
```

## 4. 结果文件校验值（sha256）

| 文件 | sha256 |
|---|---|
| `perf/member-list/results/member-list-summary.json` | `5339e79f1ae626f3560dc964c03a3c9eccd56e6bed6cf75a27df501ca7676fa6` |
| `perf/member-list/results/member-list-metrics.jsonl` | `cd40e258bfe235578b2ab706de581fdb63af041b3b2e153e55088cbcc5b05832` |

> 报告自身的 sha256 见运行记录（报告写在最后，无法自包含摘要）。

## 5. 说明

* 本报告由 `perf/member-list/make_report.py` 从 `member-list-summary.json` 与
  `member-list-metrics.jsonl` 生成，可用
  `python3 scripts/verify_member_list_results.py --results perf/member-list/results` 复核。
* 全部数据为虚构测试数据，不含任何真实企业或联系人信息。
