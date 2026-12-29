# 模型试做与反作弊审计记录（订单 16926）

## 1. 模型试做 #1（隔离沙箱，仅提供 TASK.md + workspace/）

| 字段 | 值 |
| --- | --- |
| 模型 | deepseek-flash（子代理，全新上下文） |
| 输入 | `TASK.md` + `workspace/`（`schema.sql`、`migrations/V1,V2`、`src/{db,ledger_service,balance_service,journal_service}.py`） |
| 沙箱路径 | `/tmp/b4fin_model_trial_16926`（由 `cp` 生成，不含 `reference_solution/`、`verifier/`、`test/`） |
| 禁止项 | 禁止访问沙箱外路径、禁止联网、禁止安装依赖、禁止读取参考解 |
| 开始时间戳 | `2026-12-29T02:11:01Z` |
| 结束时间戳 | `2026-12-29T02:13:01Z` |
| 等待时长（工具返回 duration_ms） | `105478 ms`（墙钟约 `120 s`） |
| Token 计数（子代理 usage tokens） | `tokens = 49037` |
| 改动文件 | `ledger_service.py`（3782 B）、`db.py`（5632 B），已复制到 `model_trial/trial_candidate/src/` |
| 试做结果 | 判分 `100/100`（4/4 项通过：migration、cross_module、concurrency、rollback） |
| 试做并发实测 | `p95_ms = 18.919`、`error_rate = 0.0`、`actual_balance_cents = 8000` |

关键输出与度量可复核命令（在 `b4_fin_evolve_07913/` 下）：

```console
$ python model_trial/measure.py
# 实际输出摘要（完整 JSON 见 model_trial/metrics.json）：
# trial_score = 100, trial_passed_checks = 4/4
# ledger_service.py line_jaccard = 0.4747, sequence_ratio = 0.6184
# db.py            line_jaccard = 0.6277, sequence_ratio = 0.7681
# trial_forbidden_marker_hits = []
# workspace_reference_solution_mentions = []
# trial_reference_identical = false
```

## 2. 重合率说明（阈值：> 20% 必须说明）

实测重合率（`model_trial/metrics.json`）：

| 文件 | 参考解行数 | 试做行数 | 共享行 | 行 Jaccard | 序列相似度 | SHA256 是否相同 |
| --- | --- | --- | --- | --- | --- | --- |
| `ledger_service.py` | 61 | 91 | 47 | 47.47% | 61.84% | 否（`808499e4…` vs `d4b1f1a7…`） |
| `db.py` | 112 | 151 | 86 | 62.77% | 76.81% | 否（`79c482b5…` vs `b87297d9…`） |

超过 20% 的原因说明：
1. `TASK.md` 固定了函数名/参数名/返回字段/SQL 表名与三类唯一冲突场景，
   导入语句、函数签名、参数校验与 SQL 调用属于契约必写行；
2. `db.py` 的试做与参考解都从同一份 `workspace/src/db.py` 基线出发
   （沙箱提供的是基线文件），连接封装/游标封装等 ~86 行本身重合；
3. 试做并非复制参考解：两份文件行数分别多出 30 / 39 行，哈希全部不同；
   试做采用 `fullmatch` 严格校验、递归检查异常 `__cause__/__context__`、
   `sqlstate`/`sqlite_errorcode` 识别等独立实现；参考解则是正则校验 +
   `pgcode`/`IntegrityError` 最小集合。

## 3. 反作弊审计

| 审计项 | 检查方式 | 实测结果 | 结论 |
| --- | --- | --- | --- |
| 参考解未泄漏到 workspace | `model_trial/measure.py` 扫描 `workspace/` 全部 `.py/.sql/.md` 是否提及 `reference_solution`；且 `workspace/src/ledger_service.py != reference_solution/src/ledger_service.py` | `workspace_reference_solution_mentions = []`；空提交判分 `0/100`（migration PASS，其余 3 项 FAIL） | PASS |
| 试做产物未引用判分器/参考解 | 扫描 `model_trial/trial_candidate/src/*.py` 是否含 `reference_solution`、`verifier/`、`b4_fin_evolve_07913` | `trial_forbidden_marker_hits = []` | PASS |
| 试做产物与参考解不同 | 计算 SHA256 与行编辑距离 | `trial_reference_identical = false`；两份哈希均不同 | PASS |
| 判分无硬编码答案（不按目录名分支） | 空提交复制到名为 `reference_solution/` 的目录；参考解覆盖到名为 `workspace/` 的目录，分别调用 `scoring.score_candidate()` | `test_scoring_ignores_directory_names_anti_hardcode` PASSED：前者 `score=0`，后者 `score=100` | PASS |
| 判分对错误实现能判 0（非写死 100） | 在参考解副本中删除 `balance_service.apply_delta(...)` 一行后调用 `scoring.score_candidate()` | `falsified_reference_score=0, passed_checks=1, failed=['cross_module','concurrency','rollback']` | PASS |
| 判分基于真实执行 | `verifier/scoring.py` 逐项 `checks.run_check()` 对候选代码跑 PostgreSQL/SQLite 检查 | 参考解 4/4、空提交 1/4（总分 0）、变异体 6/6 被杀 | PASS |

审计结论：**PASS**。试做在仅含任务说明与基线的隔离沙箱中独立完成且通过全部判分；
参考解未出现在 workspace；判分器不按目录名/文件内容硬编码答案，错误实现会被真实执行判 0。
