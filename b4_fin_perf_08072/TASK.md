# 任务说明：财务中台 · 性能与容量工程（订单 #17085）

一道用于评测「模型能否在真实 PostgreSQL 上定位并修复查询性能、并发一致性与迁移回滚缺陷」的题目包。
交付根目录：`b4_fin_perf_08072/`。

- **缺陷基线**：`workspace/` —— 能跑、但迁移/缓存/并发/性能四类检查都不过。
- **参考解**：`reference_solution/` —— 修好后的实现。
- **判分器**：`verifier/run.py`（`--target workspace` / `--target reference_solution`）。
- **测试**：`test/`（迁移 4 + 缓存 3 + 并发 10 + 性能 4 = 21 项）。
- **来源与授权**：`SOURCES.md`、`LICENSE.md`；**审计**：`AUDIT.md`、`audit/`。

## 1. 故障现象

初始 `workspace/` 在判分器下 **21 项全部失败**，分三类：

| 类别 | 位置 | 缺陷 | 表现 |
|---|---|---|---|
| 迁移回滚 | `workspace/src/db.py` 的迁移解析器 | 只解析 `-- +migrate Up`，忽略 `-- +migrate Down` | down 迁移不真正回滚；缺 Down 段落的迁移也不报错 |
| 缓存失效 | `workspace/src/cache.py` | 条目不过期且 `invalidate()` 是空操作 | 更新余额后缓存仍返回旧值 |
| 幂等并发 | `workspace/src/ledger_service.py` 的 `record_ledger()` | 「先查后插」的幂等写入 | 并发相同幂等键时撞唯一约束 |
| 查询计划 | `workspace/src/ledger_service.py` 的 `get_daily_summary()` + `V2__add_balance_index.sql` | 通过视图 `v_account_daily_summary` 过滤派生列 `post_date`，索引也建得不对 | PostgreSQL 走 `Seq Scan`（全表扫描），P95 超阈值 |

参考解的修法（供对照，**不是唯一解**）：迁移解析器同时认 Up/Down 且缺段报错；
缓存按账户维护递增 epoch、`invalidate()` 提升 epoch 并拒绝回填旧值；
`record_ledger()` 改用 `INSERT ... ON CONFLICT (idempotency_key) DO NOTHING` 再回读；
`SUMMARY_SQL` 直接查 `ledger_entries` 并用 `posted_at` 半开区间谓词命中
`(account_id, posted_at DESC)` 部分索引。

## 2. 启动与运行

需要 PostgreSQL 13+（实测 16.16）。默认用 `docker-compose.yml` 起本地库：

```bash
cd b4_fin_perf_08072
docker compose up -d --wait            # PostgreSQL 16，宿主端口 5432，库 postgres

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt        # psycopg2-binary>=2.9,<3 ; pytest>=8.0
export FIN_DB_DSN="host=127.0.0.1 port=5432 user=finance password=finance dbname=postgres"

# 判分（21 项：迁移 4 + 缓存 3 + 并发 10 + 性能 4）
python verifier/run.py --target workspace             # 预期 score=0.0, passed=0/21
python verifier/run.py --target reference_solution    # 预期 score=100.0, passed=21/21

# 单项测试
pytest test/migration_test.py -v
pytest test/cache_test.py -v
pytest test/concurrency_test.py -v
pytest test/perf_test.py -v
pytest test/mutation_test.py -v      # 变异测试，结果写 mutation_report.txt
pytest test/deliverable_test.py -v   # 交付物验收（6 条标准各 1 个测试）

# 反作弊 / 阈值硬编码审计
python scripts/ast_config_scan.py
python scripts/anti_cheat_audit.py
```

**连接串口径**：`FIN_DB_DSN` 指向真实 PostgreSQL；`docker-compose.yml` 映射 `5432:5432`，
`test/helpers.py` 默认 `PGPORT=5432` / `PGUSER=finance`，与上面完全一致。
测试不使用 skip；每个用例自建/自销临时库，需要 `CREATEDB` 权限。

## 3. 阈值载体（无硬编码）

阈值集中在 `test/config.py`，**每次调用读取环境变量**；改 env 后重跑即生效，无需重启数据库，
`unset` 即回滚到默认值。

| 参数 | 环境变量 | 默认 |
|---|---|---|
| P95 阈值(ms) | `FIN_PERF_P95_MS` | 30 |
| 并发读 P95 阈值(ms) | `FIN_PERF_CONCURRENT_P95_MS` | 100 |
| 最大错误率 | `FIN_ERROR_RATE_MAX` | 0.002 |
| 种子行数 | `FIN_SEED_ROWS` | 1000000 |
| 并发数 | `FIN_CONCURRENCY` | 10 |
| 查询轮数 | `FIN_QUERY_ROUNDS` | 10 |
| 最大锁等待(ms) | `FIN_MAX_LOCK_WAIT_MS` | 2000 |
| 期望索引名 | `FIN_EXPECTED_INDEX` | `idx_ledger_entries_account_posted` |

`scripts/ast_config_scan.py` 用 AST 扫描证明阈值字面量只出现在 `test/config.py`（实测
`scanned_files=9 threshold_literal_violations=0`）。

## 4. 验收口径

| # | 验收标准 | 判据 |
|---|---|---|
| 1 | Harbor 任务环境「财务中台·性能与容量工程」四件套齐全且可稳定复现 | 30 个必需文件存在且非空（含本文件 `TASK.md`）；compose 暴露 5432；`helpers.py` 默认端口与之一致 |
| 2 | 参考解通过判分，空提交不通过 | `verifier/run.py --target reference_solution` 得 21/21；`--target workspace` 得 0/21 |
| 3 | 测试经变异测试验证并附结果 | 6 个算子 / 4 类变异，杀死率 ≥ 80%，结果写 `mutation_report.txt` |
| 4 | 附里程碑拆解、依赖图、各里程碑检查点 | `AUDIT.md` 与里程碑文档齐全，各检查点可执行 |
| 5 | 交付前完成一次模型试做与反作弊审计并附记录 | `audit/model_trial_log.json`、`audit/model_trial_output.md` 与反作弊审计表齐全 |
| 6 | 附来源与授权说明 | `SOURCES.md` 逐文件覆盖全部交付文件，标注许可证与训练/改写授权 |

## 5. 约束

- 只允许改 `workspace/` 下的实现与迁移；**不得**修改 `verifier/`、`test/`、`reference_solution/`。
- 不得硬编码阈值（阈值必须走 `test/config.py` 的环境变量载体，AST 扫描会查）。
- 不得跳过测试（测试里没有 skip 分支）。
- 需要真实 PostgreSQL，不接受 SQLite 之类的替身（行锁与并发语义依赖 PG）。

## 6. 交付

修复后的 `workspace/`（或等价实现）。判分器与测试随包提供，评审可按第 2 节逐条复核。

## 6. 里程碑拆解、依赖图与检查点

### 6.1 里程碑

| 里程碑 | 内容 | 工期 | 检查点（可执行） |
|---|---|---|---|
| **M1** | 迁移回滚修复：解析器同时认 `-- +migrate Up` / `-- +migrate Down`，缺段或空段抛 `MigrationError`；`migrate_down()` 真正回滚 | 0.5 天 | `pytest test/migration_test.py -v` ⇒ 4 项全过；`migrate up → down → up` 循环后 schema 与版本号一致 |
| **M2** | 缓存失效修复：每账户维护递增 epoch，`invalidate()` 提升 epoch 并删除条目，`get()`/`set()` 只接受与当前 epoch 一致的写入 | 1.6 天 | `pytest test/cache_test.py -v` ⇒ 3 项全过；更新余额后 `get()` 必返回新值；并发回填不写回旧值 |
| **M3** | 幂等并发修复：`record_ledger()` 改用 `INSERT ... ON CONFLICT (idempotency_key) DO NOTHING` 再按幂等键回读 | 1.2 天 | `pytest test/concurrency_test.py -v` ⇒ 10 项全过；相同幂等键并发只落一行、余额与净额守恒、无死锁 |
| **M4** | 查询计划与性能修复：`SUMMARY_SQL` 直接查 `ledger_entries` 并用 `posted_at` 半开区间谓词命中 `(account_id, posted_at DESC)` 部分索引；补齐 V2 迁移 | 0.8 天 | `pytest test/perf_test.py -v` ⇒ 4 项全过；执行计划含 `Index Scan` 而非 `Seq Scan`；P95 ≤ 30ms、并发读 P95 ≤ 100ms、错误率 ≤ 0.002 |

### 6.2 依赖图

```text
workspace ──▶ reference_solution ──▶ verifier ──▶ audit
```

阶段依赖：M1 → M2 → M3 → M4（M1 的迁移回滚是后续检查点的前置）；
M2 与 M4 可并行（互不依赖同一模块），M3 依赖 M1 的迁移结果可用。

### 6.3 检查点汇总

```bash
pytest test/migration_test.py -v   # M1
pytest test/cache_test.py -v       # M2
pytest test/concurrency_test.py -v # M3
pytest test/perf_test.py -v        # M4
pytest test/mutation_test.py -v    # 变异测试（6 算子 / 4 类，kill_rate ≥ 80%）
pytest test/deliverable_test.py -v # 交付物验收（6 条标准各 1 个测试）
python scripts/ast_config_scan.py  # 阈值无硬编码
python scripts/anti_cheat_audit.py # 反作弊审计
python verifier/run.py --target reference_solution
```
