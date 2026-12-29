# 任务说明：财务中台 · 性能与容量工程（订单 #17086 / #08073）

本目录 `b4_fin_perf_08073/` 是一套 Harbor 格式的超长程工程任务环境：
**任务说明（本文件） + 可复现环境（`workspace/` + `docker-compose.yml`） +
参考解（`reference_solution/`） + 判分器（`verifier/`） + 判分测试（`test/`）**。
所有业务数据均为虚构，不含真实生产数据、有效凭证或个人隐私。

## 1. 场景背景

财务中台把业务凭证过账到总账表 `ledger_entry`，按 `(account_no, period)` 维护
余额表 `account_balance`，并对外提供「最近流水查询」与余额缓存读取。
数据量增长到 12 万条流水后，系统同时出现四类性能与容量问题：

初始 `workspace/` 是「故障基线」：
- `workspace/migrations/V2__add_balance_index.sql` 只有 `period` 单列索引，
  缺少 `(account_no, period, created_at DESC, entry_id DESC)` 联合索引；
- `workspace/src/ledger_service.py::list_recent_entries` 把该账户+期间的全部
  流水拉回 Python 再排序切片，未使用数据库索引与 `LIMIT`；
- `workspace/src/balance_service.py::apply_delta` 用不加锁的
  `SELECT 旧值 -> Python 计算 -> UPDATE 绝对值`，高并发下丢失更新，
  且重复凭证直接抛驱动异常而不是 `PostingConflict`；
- `workspace/src/balance_service.py` 余额变更后不失效缓存；
  `workspace/src/db.py::after_commit` 立即执行回调而不是等事务提交后执行。

## 2. 需要完成的四个子任务

### 子任务 1：慢查询修复（容量工程）

- 修复 `workspace/migrations/V2__add_balance_index.sql`：`up` 段创建
  `ledger_entry (account_no, period, created_at DESC, entry_id DESC)` 联合索引，
  `down` 段删除该索引（保留 `-- migrate:up` / `-- migrate:down` 标记）。
- 修复 `workspace/src/ledger_service.py::list_recent_entries`，用单条带
  `ORDER BY created_at DESC, entry_id DESC LIMIT %s` 的 SQL 返回最近 `limit`
  条记录，不得把全量行拉回内存排序。
- 判分：seed 120,000 条流水，查询跑 10 轮取升序 P95；要求 **P95 <= 5ms**
  （环境变量 `B4FIN_PERF_P95_LIMIT_MS` 可覆盖），执行计划必须走该联合索引，
  不得出现 `Seq Scan`，返回 50 条且按时间倒序。

### 子任务 2：锁竞争消除与唯一约束

- 修复 `balance_service.apply_delta`：先确保余额行存在（`INSERT ... ON
  CONFLICT (account_no, period) DO NOTHING`），再 `SELECT ... FOR UPDATE`
  加行锁，在同一事务内更新余额；
- 修复 `ledger_service.post_entry`：用 `INSERT ... ON CONFLICT (voucher_no)
  DO NOTHING RETURNING entry_id`；未返回行时抛出 `PostingConflict`，
  由外层事务整体回滚（余额、流水均不残留）；
- 修复 `ledger_service.post_entries`：同事务内按 `(account_no, period)` 聚合
  delta，每个余额行只更新一次（消除 N+1）；
- 判分：**10 并发 × 10 轮**（同一账户、每笔 100 分借记）：
  - 错误率 = 异常数 / 总请求数 **<= 0.2%**（100 请求即 0 错误）；
  - 最终余额必须精确等于 `100 × 100 = 10000`，流水 100 行；
  - 额外校验 credit 方向、重复凭证抛 `PostingConflict` 且回滚、批量净额更新。

### 子任务 3：缓存一致性

- `balance_service.apply_delta` 在余额变化后通过 `db.after_commit` 登记缓存
  失效回调；
- `db.after_commit` 只在 `run_in_transaction()` 真正 `COMMIT` 成功后执行回调，
  异常回滚时丢弃；
- 判分：预热缓存读 1000 → 过账 500 提交 → 再读缓存必须得到 **1500**，
  不接受旧值 1000。

### 子任务 4：迁移回滚

- 迁移文件必须声明 `-- migrate:up` 与 `-- migrate:down`；
- 在全新空库按 `V1__init.sql -> V2__add_balance_index.sql` 执行
  **up → down → up** 全成功：第一次 up 后两张表存在且联合索引存在，
  V2 down 后联合索引消失，V1 down 后无表残留，第二次 up 后表与索引恢复。

## 3. 数据表结构

| 表 | 关键列 | 约束 |
|---|---|---|
| `ledger_entry` | `entry_id` PK、`voucher_no`、`account_no`、`period`、`amount_cents`、`direction`、`created_at` | `voucher_no UNIQUE`、`amount_cents > 0`、`direction IN ('debit','credit')` |
| `account_balance` | `balance_id` PK、`account_no`、`period`、`balance_cents`、`updated_at` | `UNIQUE(account_no, period)` |

接口契约（`workspace/src` 下同名函数，参考解只替换实现不改签名）：
- `db.get_conn(database_url=None)` / `db.run_in_transaction(fn, database_url=None)`
  / `db.after_commit(conn, callback)`；
- `ledger_service.post_entry(conn, voucher_no, account_no, period, amount_cents,
  direction, cache=None) -> dict`（返回含 `entry_id` 与 `balance_cents`）；
- `ledger_service.post_entries(conn, entries, cache=None) -> list[dict]`；
- `ledger_service.list_recent_entries(conn, account_no, period, limit=50) -> list[dict]`；
- `ledger_service.PostingConflict(reason=...)`；
- `balance_service.get_balance(conn, account_no, period, cache=None) -> int`；
- `balance_service.apply_delta(conn, account_no, period, delta, cache=None) -> int`；
- `cache.LocalCache(ttl_seconds=...)`（`get/set/invalidate/clear`）。

## 4. 启动步骤与判分命令

要求 PostgreSQL 13+（`docker-compose.yml` 使用 `postgres:16-alpine`，
宿主机端口 **55436**，连接串与下文 `B4FIN_DATABASE_URL` 一致）。
在 `b4_fin_perf_08073/` 目录下执行：

```bash
docker compose up -d

# 默认连接串（与 docker-compose.yml 的 55436:5432 一致）
export B4FIN_DATABASE_URL="postgresql://finlab:finlab@127.0.0.1:55436/fin_perf"

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 判分测试
pytest test/migration_test.py test/concurrency_test.py test/perf_test.py -v
pytest test/mutation_test.py -v
pytest test/deliverables_test.py -v
pytest verifier/run.py -v

# 也可直接跑判分入口：空提交必须 0 分、参考解必须 100 分
python verifier/run.py --empty
python verifier/run.py --reference
python verifier/run.py
```

PostgreSQL 不可达时 `workspace/src/db.py` 与 `verifier/checks.py` 会自动回退到
SQLite 临时文件库并输出等价结论（`detail.dialect = "sqlite"`）。

### 参数/配置载体

所有阈值与连接串只通过环境变量注入，改动后重新执行命令即生效（无需改代码）；
未设置时使用下表默认值（回滚值即默认值）：

| 环境变量 | 默认 / 回滚值 | 说明 |
|---|---|---|
| `B4FIN_DATABASE_URL` | `postgresql://finlab:finlab@127.0.0.1:55436/fin_perf` | PostgreSQL 连接串 |
| `B4FIN_SQLITE_PATH` | 未设置（回退时临时文件） | SQLite 回退文件路径 |
| `B4FIN_ERROR_RATE_THRESHOLD` | `0.002` | 并发错误率阈值（0.2%） |
| `B4FIN_CONCURRENCY_WORKERS` | `10` | 并发线程数 |
| `B4FIN_CONCURRENCY_ROUNDS` | `10` | 每线程轮数 |
| `B4FIN_CONCURRENCY_P95_LIMIT_MS` | `2000` | 并发请求 P95 上限 |
| `B4FIN_PERF_P95_LIMIT_MS` | `5.0` | 最近流水查询 P95 上限（ms） |
| `B4FIN_PERF_RUNS` | `10` | 性能测量轮数 |
| `B4FIN_PERF_WARMUPS` | `2` | 预热轮数 |
| `B4FIN_PERF_SEED_ROWS` | `120000` | 性能测试种子流水行数 |
| `B4FIN_PERF_ACCOUNTS` | `200` | 种子账户数 |
| `B4FIN_MUTATION_MIN_KILL_RATE` | `0.80` | 变异测试最低杀死率 |

## 5. 判分判据

`verifier/run.py` 执行 4 项检查，**4 项全过计 100 分，任一失败计 0 分**：

| 检查 | 判据 |
|---|---|
| `migration` | 空库 V1/V2 up→down→up 全成功；V2 联合索引 `(account_no, period, created_at)` 在 up 后存在、down 后消失；down 后无表 |
| `concurrency` | 10 并发 × 10 轮：错误率 <= 0.2%、最终余额 10000、流水 100 行；credit 方向、重复凭证 `PostingConflict` 回滚、批量净额全部正确 |
| `perf` | 120,000 行种子；查询计划走联合索引且无 `Seq Scan`；10 轮 P95 <= 5ms；返回 50 条且倒序 |
| `cache` | 预热 1000 → 过账 500 提交 → 再次读取得到 1500（提交后失效） |

硬门槛：**空提交（未改动 `workspace/`）总分必须为 0；参考解（覆盖
`reference_solution/`）总分必须为 100**。判分完全基于对候选代码的真实执行，
不含按目录名/文件名硬编码的答案分支。

## 6. 约束

- 只允许修改 `workspace/src/*.py` 与 `workspace/migrations/V2__add_balance_index.sql`；
  不得修改 `verifier/`、`test/`、`reference_solution/`。
- 不得在 `ledger_service.py` / `balance_service.py` / `cache.py` 中出现连接串、
  主机、端口等硬编码配置，也不得直接读取环境变量（配置只在 `db.py` 统一读取，
  `test/deliverables_test.py` 用 AST 扫描验证）。
- 依赖锁定于 `requirements.txt`；无外部网络与第三方 API 依赖。

## 7. 里程碑拆解、依赖图与检查点

### M1（1.0 天）：任务定义、基线 workspace 与迁移
- 交付：`TASK.md`、`workspace/src/{db,models,ledger_service,balance_service,cache}.py`、
  `workspace/migrations/{V1__init.sql,V2__add_balance_index.sql}`、`docker-compose.yml`、
  `requirements.txt`、`pytest.ini`。
- 检查点：
  1. 空库 V1 up→down→up 成功，表清单 `[] -> [account_balance, ledger_entry]`；
  2. 基线 V2 只有 `(period)` 单列索引，`pytest test/migration_test.py` 中基线用例确认缺少联合索引；
  3. 从 TASK.md 两条命令可干净启动（端口 55436 与连接串一致）。

### M2（1.2 天）：参考解（过账/锁/缓存/慢查询）
- 交付：`reference_solution/src/{db,ledger_service,balance_service}.py`、
  `reference_solution/migrations/V2__add_balance_index.sql`。
- 检查点：
  1. `pytest test/migration_test.py test/concurrency_test.py test/perf_test.py -v` 全绿；
  2. 并发 10×10：错误率 0%、最终余额 10000、流水 100 行；
  3. 性能 120,000 行 10 轮：基线 P95 约 11.5ms（Seq Scan）→ 参考解约 0.27ms（Index Scan）；
  4. 缓存：提交后再次读取 1500（基线 1000 陈旧值）。

### M3（1.0 天）：判分器、测试与变异测试
- 交付：`verifier/{run.py,checks.py}`、`test/{migration,concurrency,perf,mutation}_test.py`、
  `mutation_report.txt`。
- 检查点：
  1. `python verifier/run.py --empty` 输出 `score=0/100`；
  2. `python verifier/run.py --reference` 输出 `score=100/100`；
  3. `pytest test/mutation_test.py -v` 杀死率 >= 80%（实测 6/6 = 100%），报告含 6 个算子状态。

### M4（0.8 天）：模型试做、反作弊审计与来源授权
- 交付：`AUDIT.md`、`model_trial/`、`SOURCES.md`、`LICENSE.md`、`test/deliverables_test.py`。
- 检查点：
  1. `AUDIT.md` 记录模型试做的输入/输出、开始结束时间戳、等待时长、token 计数；
  2. 反作弊审计确认 workspace 未泄露参考解、判分无目录名硬编码、错误实现被判 0；
  3. `SOURCES.md` 覆盖全部交付文件，`LICENSE.md` 为 MIT 且允许改写/训练/评测；
  4. `pytest test/deliverables_test.py -v` 全绿。

### 依赖图

```text
workspace --> reference_solution --> verifier --> audit
    |                 |                  ^
    |                 |                  |
    +--> migrations/V1,V2              test/*
    |                 |                  |
    +--> test/migration_test.py --------+
    +--> test/concurrency_test.py ------+   (迁移测试与并发测试并行)
```

- 串行主链：`workspace` 初始代码与表结构完成后，才能在其上写
  `reference_solution`；`reference_solution` 覆盖 `workspace` 后才可运行
  `verifier` 判分；`audit` 依赖 workspace/reference/verifier 的最终输出。
- 并行分支：`test/migration_test.py`（迁移链）与
  `test/concurrency_test.py`（行锁/唯一约束）互不依赖，可并行开发与执行。
- `audit` 的结论由 `model_trial/` 指标、`AUDIT.md` 记录与 `verifier/run.py`
  输出共同支撑。
