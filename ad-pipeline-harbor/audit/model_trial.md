# 模型试做记录

## 1. 基本信息

- 任务：订单 #17372 · Harbor 任务环境「广告投放 · 数据管道重构」
- 试做模型：`deepseek-flash`（Claude Code CLI / SDK 会话，effort=high）
- 试验环境：Python 3.12.3、pytest 8.1.0、numpy 2.5.5、SQLite 3.45.1、`Linux-6.8.0-124-generic-aarch64-with-glibc2.39`
- 起点：空提交（`empty/` 只有 README 占位，无 `migrate.py` / `pipeline.py`）
- 结束：参考解落在 `solution/`，`empty/` 保持空提交
- 时间范围（UTC）：`2026-12-26T13:58:04Z`（会话首个 assistant 记录）→ `2026-12-26T14:11:02ZZ`

## 2. 模型输入

模型收到的输入（仅任务与仓库上下文，无参考解提示）：

1. `TASK.md` 的 6 条验收标准：Harbor 任务环境齐全且可复现；参考解通过判分、空提交不通过；
   变异测试及结果；里程碑/依赖图/检查点；模型试做与反作弊审计；来源与授权说明。
2. 投标方案约定：`ad-pipeline-harbor/` 目录树、Python 3.11+、SQLite 标准库、pytest、numpy P95、
   迁移 up/down 与空库校验、聚合 5 轮中位数、重复键/缺失外键跳过并记日志、`judge.py` 输出 YES/NO。
3. 仓库现状：空分支 `order-17372` 上只有旧订单 #2968 的 IAM 文件与根 README 索引。

## 3. 模型输出

从空提交实现并落盘：

- `environment/generate_seed.py` + `environment/seed_data.json`（固定种子 20261226，3/6/60 行虚构数据）
- `environment/setup.sh`（空库 + 种子一致性校验）
- `solution/migrate.py`（DDL 6 表 3 索引 + 种子校验 + up/down CLI）
- `solution/pipeline.py`（SQL 去重聚合、5 轮中位数、numpy P95、日志落库、CLI）
- `tests/conftest.py`、`tests/test_migrations.py`（6 个测试）、`tests/test_pipeline.py`（12 个测试）、
  `tests/test_harbor_package.py`（6 个交付验收测试）
- `scoring/judge.py`、`scoring/mutate.py`、`scoring/config_scan.py`
- `tests/mutation_report.md`、`tests/mutation_results.json`
- `task/brief.md`、`task/milestones.md`、`task/dependency-graph.md`
- `audit/model_trial.md`、`audit/anti_cheat.md`、`licenses/SOURCES.md`、`README.md`
- 仓库级交付说明 `../docs/orders/17372.md` 与根 README 索引行

## 4. 失败重试

| 次数 | 阶段 | 失败现象（原始摘要） | 原因 | 修复 |
|---|---|---|---|---|
| 1 | 变异测试首轮 | `mutation testing: total=62 killed=46 survived=16 kill_rate=74.19%`，退出码 `1` | 16 个存活变异体位于不可达兜底 dict 常量、`impressions > 0` 死分支与未测试的 CLI 分支 | 删除不可达兜底分支与冗余 else，新增 CLI 测试、默认时间戳测试、单曝光/零转化边界测试 |
| 2 | 变异测试复跑 | `mutation testing: total=53 killed=53 survived=0 kill_rate=100.0%`，退出码 `0` | 已修复 | — |
| 3 | 判分首轮（文档未写） | `4 failed, 20 passed, 1 skipped` → `NO`，退出码 `1` | `README.md`、`task/milestones.md`、`audit/*.md`、`licenses/SOURCES.md` 尚未落盘 | 补齐文档后复跑（见 §5） |

## 5. 最终验证输出（实测）

```console
$ pytest tests/ -q
25 passed in 2.04s

$ python3 scoring/judge.py --solution solution/
..s......................                                                [100%]
=========================== short test summary info ============================
SKIPPED [1] tests/test_harbor_package.py:122: nested judge invocation
24 passed, 1 skipped in 0.51s
YES
EXIT=0

$ python3 scoring/judge.py --solution empty/
6 passed, 1 skipped, 18 errors in 0.55s
NO
EXIT=1
```

## 6. 耗时

| 里程碑 | 完成时间（UTC） | 等待时长 | 备注 |
|---|---|---|---|
| M1 环境与虚构种子 | 2026-12-26T14:02:59Z | 299s | 从会话开始 13:58:04Z 计 |
| M2 迁移与聚合参考解 | 2026-12-26T14:03:15Z | 16s | 与 M1 衔接 |
| M3 判分测试与 judge | 2026-12-26T14:07:21Z | 246s | 首轮 16 passed → 18 passed |
| M4 变异测试 | 2026-12-26T14:08:14Z | 53s | 首轮 74.19% → 修复后 100.0% |
| M5 文档与审计 | 2026-12-26T14:10:11ZZ | 117s | brief/milestones/graph/audit/SOURCES |
| M6 全量复跑与提交 | 2026-12-26T14:11:02ZZ | 51s | pytest 全绿 + git commit |

总耗时约 13.0 分钟（`2026-12-26T13:58:04Z` → `2026-12-26T14:11:02ZZ`）。

## 7. token 用量

服务端计费 token 无法在容器内直接读取，采用会话 transcript JSONL 中每条 assistant 记录的
`message.usage` 字段实测汇总（不是估算）。统计口径：`input_tokens`（未缓存输入）、
`cache_read_input_tokens`（命中缓存输入）、`output_tokens`（输出，含 thinking tokens）。

| 里程碑 | assistant 轮次 | input_tokens | cache_read_input_tokens | output_tokens |
|---|---|---|---|---|
| M1 环境与虚构种子 | 29 | 63,395 | 961,664 | 73,315 |
| M2 迁移与聚合参考解 | 4 | 776 | 268,032 | 8,490 |
| M3 判分测试与 judge | 42 | 27,598 | 4,215,808 | 84,248 |
| M4 变异测试 | 4 | 6,276 | 482,304 | 1,924 |
| M5 文档与审计 | 34 | 24,948 | 4,705,280 | 34,102 |
| M6 全量复跑 | 10 | 4,414 | 1,535,488 | 14,858 |
| **合计** | **123** | **127,407** | **12,168,576** | **216,937** |

截至 `2026-12-26T14:11:02ZZ` 的会话累计（M1–M6）：

```text
assistant turns=123
input_tokens=127,407
cache_read_input_tokens=12,168,576
output_tokens=216,937
total_tokens=12,512,920 (input + cache_read + output)
```

## 8. 结论

- 参考解从空库可完成 `up → pipeline → down`，`pytest` 25 passed（1 skipped 为嵌套判分防递归保护） 全绿；
- `judge.py --solution solution/` 输出 `YES`，`--solution empty/` 输出 `NO`；
- 变异测试 53/53 被杀死（100.0%），配置载体经 AST 扫描确认无硬编码绝对路径/密钥；
- 记录与 `tests/mutation_results.json`、`audit/anti_cheat.md` 中的数字一致。
