# Harbor 任务：财务中台 · 故障诊断与恢复（困难）

> 订单 17004 / 任务编号 `b4_fin_diag_07991`。本目录是一个自包含的 Harbor 任务环境：
> `workspace/` 是带故障的初始工作区（提交物），`reference_solution/` 是参考解，
> `verifier/run.py` 是判分器，`tests/` 与 `test/mutation_test.py` 是判分测试与变异测试。
> 所有数据均为固定公式生成的虚构数据，无需外部账号、SSO、真实财务系统或网络服务。

## 1. 场景与不变量

财务中台夜间结算中断后，账务库同时存在四类真实工程故障：

| # | 故障类别 | 故障位置 | 现象 |
|---|---|---|---|
| 1 | 慢查询 | `workspace/ledger_service.py::list_statement` | N+1：每条分录再查一次 `account_balance`，2000 条明细 P95 约 145ms |
| 2 | 行锁竞争 | `workspace/ledger_service.py::transfer` | 按调用方顺序加行锁，20 线程双向并发大量 `lock_timeout` |
| 3 | 事务半提交 | `workspace/migrations/V2__seed_data.sql` + `workspace/settlement.py` | `BATCH-202611-003` 停在 `processing`，借贷各 60000 ≠ total 125000，ACC-1005 幽灵扣款 65000 |
| 4 | 迁移失败 | `workspace/migrations/V3__settlement_integrity.sql` | 未处理重复 `batch_reference` 就建唯一索引导致 V3 失败，且缺少 `.down.sql` |

数据表：`account_balance`、`settlement_batch`、`ledger_entry`（V3 修复后新增
`settlement_repair_log`，V4 新增 `v_account_reconciliation` 视图与
`idx_ledger_account_posted` 覆盖索引）。`workspace/schema.sql` 是 V1 + V2 的合并快照。

必须保持的不变量：

1. `balance_cents = opening_balance_cents + SUM(credit - debit)` 的所有分录净额；
2. 状态为 `processing`/`settled` 的批次，借贷发生额必须都等于 `total_cents`；
3. `batch_reference` 全局唯一；
4. 迁移链在全新空库上 `up -> down -> up` 必须全部成功。

## 2. 环境与启动命令

- 依赖：Python 3.11+、PostgreSQL 13+、`psycopg2-binary`、`pytest`、`pytest-timeout`、`PyYAML`
  （版本锁定见 `requirements.txt`）。
- 连接参数与阈值唯一来源：`workspace/config.py`（环境变量覆盖，取消变量即回滚；
  默认 PostgreSQL `127.0.0.1:55442`，用户/库 `finance/finance_diag`，本地虚构口令）。
- 有 Docker：`cd b4_fin_diag_07991 && docker compose up -d`。
- 无 Docker：`python scripts/pg_local.py ensure` 自动在 `.pglocal/` 拉起一次性 PostgreSQL 集群。

```bash
cd b4_fin_diag_07991
python -m pip install -r requirements.txt
python scripts/pg_local.py ensure         # 或 docker compose up -d

# 判分：空提交必须 0 分，参考解必须 100 分
python verifier/run.py --baseline-empty
python verifier/run.py --baseline-reference

# 判分测试 + 变异测试 + 交付物自检
pytest tests/ -v
pytest test/mutation_test.py -q

# 反作弊审计与配置硬编码 AST 扫描
python scripts/anti_cheat_audit.py
python scripts/config_scan.py
```

环境变量（默认值即回滚值，改后下次进程启动生效）：
`B4_PG_HOST=127.0.0.1`、`B4_PG_PORT=55442`、`B4_PG_USER=finance`、
`B4_PG_PASSWORD=finance_local`、`B4_PG_DB=finance_diag`、
`B4_PG_DSN=`、`B4_SLOW_P95_MS=50`、`B4_SLOW_QUERY_LIMIT=2000`、
`B4_SLOW_QUERY_ROUNDS=10`、`B4_LOCK_TIMEOUT_MS=300`、`B4_LOCK_THREADS=20`、
`B4_LOCK_ROUNDS=10`、`B4_MUTATION_MIN_KILL=80`、`B4_TRIAL_MODEL=deepseek-flash`、
`B4_TRIAL_MAX_TOKENS=16384`。

## 3. 故障注入与判分口径

- 判分器先对 `workspace/` 副本执行迁移链；V3 故障版本在重复 `batch_reference`
  处失败且缺少 down 回滚脚本。参考解用 `reference_solution/migrations/V3__fix_settlement.sql`
  替换 V3：确定性给重复引用加 `-DUP-<batch_id>` 后缀、把不完整批次回滚为 `failed`、
  删除其半提交分录、按 `期初 + 剩余总账净额` 重算所有余额、写 `settlement_repair_log`，
  最后建唯一索引；配套 `.down.sql` 删除索引/列/日志表。
- `reference_solution/ledger_service.py`：`list_statement` 改单条 JOIN（配合 V4 覆盖索引）；
  `transfer` 按 `account_id` 升序 `FOR UPDATE`；`reconcile_batches` 在单事务内清理半提交
  分录、重算余额、写日志并返回修复批次数。
- 判分权重（总分 100）：`schema_and_repair=10`、`slow_query=20`、`lock_contention=20`、
  `half_commit_repair=25`、`migration_roundtrip=25`。空提交五项全失败得 0 分；参考解五项
  全过得 100 分。
- 口径：慢查询每条 SQL 执行 10 轮取 P95（默认阈值 50ms）；锁等待 20 线程×10 轮统计
  超时/死锁且总余额守恒；半提交修复要求 drift=0、broken=0、失败批次无残留分录且 repair log>=1；
  迁移在全新空库执行 `up -> down -> up`，任一失败即不通过。

## 4. 里程碑拆解与依赖图

```text
M1 建库与种子数据（schema.sql, V1__init_schema, V2__seed_data）
 │
 ├──> M2 故障注入与参考解（V3 故障迁移, settlement.py, reference_solution/ledger_service.py,
 │                          reference_solution/migrations/V3__fix_settlement.sql/.down.sql）
 │         │
 │         ├──> M3 判分器与变异测试（verifier/run.py, tests/, test/mutation_test.py,
 │         │                          mutation_report.txt）
 │         └──> M4 模型试做与反作弊审计（scripts/run_ai_trial.py, scripts/anti_cheat_audit.py,
 │                                        scripts/config_scan.py, AUDIT.md, SOURCES.md, LICENSE.md）
 │
 └──> M3（判分器需要在全新空库重放 M1→M2 的迁移链）
```

顺序约束：建库（M1）→ 故障注入与参考解（M2）→ 判分/变异（M3）→ 模型试做与反作弊审计（M4）；
M3 同时依赖 M1 的空库种子与 M2 的故障/参考解，M4 证据必须覆盖 M1–M3 的真实运行输出。

### 各里程碑检查点

| 里程碑 | 检查点命令 | 通过标准 | 实测结果 |
|---|---|---|---|
| M1 建库与种子 | `python scripts/pg_local.py ensure`；`python -c` 走 `db.apply_migrations` | V1/V2 可在全新库执行，8 账户 / 4 批次 / 24000+ 分录 | 通过；V1+V2 迁移成功，种子 24006 条分录 |
| M2 故障注入与参考解 | `python verifier/run.py --baseline-empty` 与 `--baseline-reference` | 空提交 0 分（五项全失败）；参考解 100 分（五项全通过） | 通过；empty=0/100，reference=100/100 |
| M3 判分与变异 | `pytest tests/ -q`；`pytest test/mutation_test.py -q` | 判分测试全过；变异杀灭率 ≥80% 且 `mutation_report.txt` 存在 | 通过；变异 8/8 杀死，杀灭率 100% |
| M4 模型试做与审计 | `python scripts/run_ai_trial.py`；`python scripts/anti_cheat_audit.py`；`python scripts/config_scan.py` | 模型试做 7/7 字段匹配；反作弊 8/8 检查通过且 findings=[]；AST 扫描 violations=[] | 通过；模型 `deepseek-flash` 7/7，审计 8/8，扫描 0 违规 |

## 5. 时间戳 / 等待时长 / token 记录

| 阶段 | 时间戳（+08:00） | 墙钟 / 等待时长 | token 记录 |
|---|---|---|---|
| M1 建库与种子 | 2026-12-29T10:25:34+08:00 | `scripts/check_migrations.py`：up=[V1,V2,V3,V4]、down=[V4,V3,V2,V1]、down 后业务表=0 张 | 未调用模型（0） |
| M2 故障注入与参考解 | 2026-12-29T10:26:20+08:00 | 参考解判分 1582.2ms（空提交 6371.8ms，因 198 次 lock_timeout 等待）；`audit/verification_summary.json` | 未调用模型（0） |
| M3 判分与变异 | 2026-12-29T10:43:29+08:00 | 变异测试 8 个变异体总耗时 13522.0ms（`mutation_report.txt` 原始记录） | 未调用模型（0） |
| M4 模型试做与审计 | 2026-12-29T10:32:28+08:00 | 模型调用耗时 33.983s；等待响应期间无重试 | input_tokens=151，output_tokens=4449，cache_read_input_tokens=896，cache_creation_input_tokens=0（见 `audit/ai_trial_raw.json`） |

> 说明：执行层未暴露本会话总 token 计数；上表 token 为模型试做 API 响应中的真实 usage 字段，
> 其余阶段如实记为 0（未调用模型）。原始证据：`audit/ai_trial_raw.json`、
> `mutation_report.txt`、`audit/verification_summary.json`。
