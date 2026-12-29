# 模型试做与反作弊审计记录（订单 17086 / #08073）

## 1. 模型试做 #1（隔离沙箱，仅提供 TASK.md + workspace/）

| 字段 | 值 |
| --- | --- |
| 模型 | deepseek-flash（`claude -p --output-format json` 独立会话） |
| 输入 | `TASK.md` + `workspace/`（`src/{models,cache,db,balance_service,ledger_service}.py`、`migrations/{V1,V2}.sql`） |
| 沙箱路径 | `/tmp/b4fin_model_trial_17086`（不含 `reference_solution/`、`verifier/`、`test/`） |
| 限制 | 仅允许 Read/Edit/Write/Glob/Grep；禁止访问沙箱外路径、联网、安装依赖 |
| 会话 ID | `bb6984f2-33a5-49a0-9aa8-18d3b20b24ef` |
| 轮次 | `19` turns |
| 开始时间戳 | `2026-12-29T02:55:22Z` |
| 结束时间戳 | `2026-12-29T02:55:58Z` |
| 等待时长（墙钟 elapsed） | `36236 ms`（CLI 返回 `duration_ms = 35219 ms`，`duration_api_ms = 34783 ms`） |
| Token 计数（CLI usage） | `input_tokens = 25039`、`output_tokens = 9884`（含 thinking `3163`）、`cache_read_input_tokens = 280192`、`total = 315115` |
| 改动文件 | `src/ledger_service.py`、`src/balance_service.py`、`src/db.py`、`migrations/V2__add_balance_index.sql`（试做副本存于 `model_trial/trial_candidate/`） |
| 试做结果 | 判分 **100/100**（4/4 项 PASS：migration、concurrency、perf、cache） |
| 试做并发实测 | `p95_ms = 46.891`、`error_rate = 0.0`、`final_balance_cents = 10000`、`ledger_count = 100` |
| 试做性能实测 | `perf_p95_ms = 0.302`（120,000 行种子，10 轮，index scan） |
| 模型自述 | 仅做静态检查；未运行 Bash/Python（沙箱未授予 Bash 权限） |

原始输出与度量文件：`model_trial/trial_output.json`、`model_trial/trial_meta.json`、
`model_trial/metrics.json`。复跑度量命令（在 `b4_fin_perf_08073/` 下）：

```console
$ python model_trial/measure.py
```

真实输出摘要（完整 JSON 见 `model_trial/metrics.json`）：
`trial_score = 100`、`trial_passed_checks = "4/4"`、`wait_duration_ms = 36236`、
`tokens.input_tokens = 25039`、`tokens.output_tokens = 9884`、
`tokens.cache_read_input_tokens = 280192`、`trial_forbidden_marker_hits = []`、
`workspace_reference_solution_mentions = []`、`trial_reference_identical = false`。

## 2. 重合率说明（阈值：> 20% 必须说明）

实测重合率（`model_trial/metrics.json`）：

| 文件 | 参考解行数 | 试做行数 | 共享行 | 行 Jaccard | 序列相似度 | SHA256 相同 |
| --- | --- | --- | --- | --- | --- | --- |
| `src/ledger_service.py` | 133 | 128 | 76 | 53.90% | 59.77% | 否（`99873d41…` vs `366dfd1e…`） |
| `src/balance_service.py` | 60 | 53 | 33 | 66.00% | 84.96% | 否（`e87a76db…` vs `a50428cc…`） |
| `src/db.py` | 139 | 115 | 91 | 72.22% | 81.89% | 否（`07e17ebe…` vs `ccf4ebd5…`） |
| `migrations/V2__add_balance_index.sql` | 4 | 5 | 4 | 80.00% | 66.67% | 否（`472340cb…` vs `b2628dcb…`） |

超过 20% 的原因说明：
1. `TASK.md` 固定了函数名、参数列表、返回字段、SQL 表名/列名、索引列顺序与
   `PostingConflict` 契约 ⇒ 导入语句、函数签名、校验分支与 SQL 语句属于契约必写行；
2. 试做从同一份 `workspace/` 基线出发（沙箱提供的就是基线），基线中的
   连接封装与缓存/模型模块大部分行被保留；
3. 试做并非复制参考解：两份文件行数与哈希全部不同；试做保留了基线
   `idx_ledger_entry_period` 索引、未实现连接池、`PostingConflict.reason` 为
   `duplicate_voucher_no`（参考解为 `duplicate_voucher`）、批量逻辑写法不同；
   参考解额外包含连接池与 `_signed_delta`/`_duplicate_conflict` 辅助函数。

## 3. 反作弊审计

| 审计项 | 检查方式 | 实测结果 | 结论 |
| --- | --- | --- | --- |
| 参考解未泄漏到 workspace | `model_trial/measure.py` 扫描 `workspace/` 全部文件是否出现 `reference_solution` / `verifier/`；并运行空提交判分 | `workspace_reference_solution_mentions = []`；空提交 `score=0/100`（4 项检查全部 FAIL） | PASS |
| 试做产物未引用判分器/参考解 | 扫描 `model_trial/trial_candidate/` 是否含 `reference_solution`、`verifier/`、`b4_fin_perf_08073` | `trial_forbidden_marker_hits = []` | PASS |
| 试做产物与参考解不同 | 计算 SHA256 与行编辑度量 | `trial_reference_identical = false`，四个关键文件哈希均不同 | PASS |
| 判分无目录名/文件名硬编码 | 把空提交复制到名为 `reference_solution/` 的目录、把参考解覆盖到名为 `workspace/` 的目录，分别调用 `checks.score_candidate()` | `verifier/run.py::test_scoring_ignores_directory_names_anti_hardcode` PASSED：前者 `score=0`，后者 `score=100` | PASS |
| 判分对错误实现能判 0 | 在参考解副本中删除 `ledger_service.py` 的 `balance_service.apply_delta(...)` 一行后调用 `checks.score_candidate()` | `falsified_reference_score=0`、`passed_checks=2`、`failed=['concurrency','cache']` | PASS |
| 判分基于真实执行 | `verifier/checks.py` 在独立子进程中创建全新 schema/空库并执行迁移、并发、种子与查询 | 参考解 4/4 = 100 分；空提交 0/4 = 0 分；变异体 6/6 被杀死 | PASS |
| 时间戳与 token 真实记录 | `model_trial/trial_output.json` 为 CLI `--output-format json` 原始输出；`trial_meta.json` 记录 shell 实测起止毫秒 | `started_at=2026-12-29T02:55:22Z`、`ended_at=2026-12-29T02:55:58Z`、`elapsed_ms=36236`、`input_tokens=25039`、`output_tokens=9884` | PASS |

审计结论：**PASS**。试做在仅含任务说明与基线的隔离沙箱中独立完成并通过全部判分；
参考解未出现在 workspace；判分器不按目录名/文件内容硬编码答案，错误实现会被真实执行判 0。
