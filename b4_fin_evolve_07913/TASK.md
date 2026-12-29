# 任务说明：财务中台 · 跨模块功能演进（订单 #16926）

本目录 `b4_fin_evolve_07913/` 是一套 Harbor 格式的超长程工程任务环境：
**任务说明（本文件） + 可复现环境（`workspace/` + `docker-compose.yml`） +
参考解（`reference_solution/`） + 判分器（`verifier/`） + 判分测试（`test/`）**。
所有业务数据均为虚构，不含真实生产数据、有效凭证或个人隐私。

## 1. 场景背景

财务中台把一笔业务凭证过账到总账表 `ledger_entry`，并需要联动：
- 更新账户余额表 `account_balance`（按 `account_no` + `period` 维度）；
- 写入明细账表 `journal_line`（每笔过账借贷两行，保持借贷相等）。

初始 `workspace/` 是「故障基线」：
- `workspace/src/ledger_service.py::post_entry` 只写 `ledger_entry`，没有调用
  余额服务与明细服务；
- `workspace/src/db.py::transaction()` 异常路径不 rollback，
  `is_unique_violation()` 恒返回 `False`；
- 其余模块已提供：`workspace/src/balance_service.py`（含 `SELECT ... FOR UPDATE`
  行锁）、`workspace/src/journal_service.py`、`workspace/migrations/`（V1/V2）。

## 2. 需要完成的三个子任务

### 子任务 1：跨模块过账写入

实现 `workspace/src/ledger_service.py::post_entry(conn, ...)`：
1. 参数校验：`voucher_no` / `account_no` 非空，`period` 形如 `YYYY-MM`，
   `amount_cents > 0`，`direction ∈ {"debit", "credit"}`，否则 `ValueError`；
2. 在**同一个事务**内依次：
   - 插入 `ledger_entry` 并取得 `entry_id`（`voucher_no` 唯一）；
   - 调用 `journal_service.post_journal_lines(...)` 写借贷两行明细；
   - 调用 `balance_service.apply_delta(...)` 更新余额（`debit` 为 `+amount_cents`，
     `credit` 为 `-amount_cents`）；
   - 调用 `balance_service.get_balance(...)` 读回最新余额；
3. 返回 dict，至少包含：
   `entry_id`、`voucher_no`、`account_no`、`period`、`amount_cents`、
   `direction`、`balance_cents`、`journal_lines`（=2）。

### 子任务 2：余额行锁并发

`balance_service.apply_delta` 使用 `SELECT ... FOR UPDATE` 行锁（SQLite 回退路径
由 `db.py` 剥离 `FOR UPDATE` 并用 `BEGIN IMMEDIATE` 串行化）。过账服务必须把
余额更新放在事务内，保证并发下余额不丢更新：
- 判分跑 **10 轮 × 8 并发**（同一 `account_no` + `period`，每笔 100 分借记）；
- 延迟取升序第 95 百分位（nearest-rank P95），**P95 等待 <= 500ms**；
- 锁等待超过 500ms 计一次竞争（报告 `contention_count`）；
- **错误率 = 异常数 / 总请求数 <= 5%**；
- 最终余额必须精确等于 `80 × 100 = 8000`，`ledger_entry` 80 行、
  `journal_line` 160 行。

### 子任务 3：明细回滚与唯一约束

`workspace/migrations/V2__add_balance_constraint.sql` 给
`account_balance(account_no, period)` 加唯一约束（up 加、down 删）。
`post_entry` 必须识别唯一约束冲突（`db.is_unique_violation`），
**整条事务回滚**（`ledger_entry`、`journal_line`、`account_balance` 均不残留），
并抛出 `ledger_service.PostingConflict`（`reason="unique_constraint_violation"`）。
需要覆盖三类冲突：
1. 重复 `voucher_no`（`ledger_entry.voucher_no UNIQUE`）；
2. 明细唯一键冲突（`journal_line UNIQUE(entry_id, line_no)`）；
3. 余额唯一约束冲突（`account_balance(account_no, period)`）。

## 3. 数据表结构

| 表 | 关键列 | 约束 |
|---|---|---|
| `ledger_entry` | `entry_id` PK、`voucher_no`、`account_no`、`period`、`amount_cents`、`direction`、`created_at` | `voucher_no UNIQUE`、`amount_cents > 0`、`direction IN ('debit','credit')` |
| `account_balance` | `balance_id` PK、`account_no`、`period`、`balance_cents`、`updated_at` | V2 加 `UNIQUE(account_no, period)` |
| `journal_line` | `line_id` PK、`entry_id` FK→`ledger_entry`、`line_no`、`account_no`、`period`、`debit_cents`、`credit_cents`、`created_at` | `UNIQUE(entry_id, line_no)`、`ON DELETE CASCADE` |

迁移文件：
- `workspace/migrations/V1__init.sql`：建三表 + 基础索引，`-- migrate:up` / `-- migrate:down`；
- `workspace/migrations/V2__add_balance_constraint.sql`：up 加唯一约束、down 删约束；
- `workspace/schema.sql`：初始结构（**不含**余额唯一约束）。

## 4. 启动步骤与判分命令

要求 PostgreSQL 14（`docker-compose.yml` 使用镜像 `postgres:14-alpine`，
宿主机端口 **55434**，连接串与下文 `B4FIN_DATABASE_URL` 一致）。
在 `b4_fin_evolve_07913/` 目录下执行：

```bash
docker compose up -d

# 默认连接串（与 docker-compose.yml 端口 55434 一致）
export B4FIN_DATABASE_URL="postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve"

python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 判分测试（迁移 up→down→up / 跨模块 / 并发 / 唯一约束回滚）
pytest test/migration_test.py test/concurrency_test.py -v
pytest test/mutation_test.py -v
pytest verifier/run.py -v

# 也可直接跑判分入口：校验空提交 0 分、参考解 100 分
python verifier/run.py
```

`B4FIN_DATABASE_URL` 是唯一连接串载体：改动后重跑命令即生效（无需改代码）；
回滚值即默认值 `postgresql://finlab:finlab@127.0.0.1:55434/fin_evolve`。
PostgreSQL 不可达时 `verifier/` 与 `workspace/src/db.py` 会自动回退到 SQLite
临时库，输出等价结论（详情见 `docs/orders/16926.md` §4）。

阈值环境变量（回滚值即默认值）：
`B4FIN_ERROR_RATE_THRESHOLD=0.05`、`B4FIN_P95_LIMIT_MS=500`、
`B4FIN_CONCURRENCY_ROUNDS=10`、`B4FIN_CONCURRENCY_WORKERS=8`、
`B4FIN_MUTATION_MIN_KILL_RATE=0.80`。

## 5. 判分判据

`verifier/run.py` 执行 4 项检查，**4 项全过计 100 分，任一失败计 0 分**：

| 检查 | 判据 |
|---|---|
| `migration` | 全新空库 V1/V2 up→down→up 成功；三表存在；`account_balance` 唯一约束含 `(account_no, period)`；down 后无表 |
| `cross_module` | 两笔过账（借 12500 / 贷 5000）后余额 7500；`journal_line` 4 行且借贷各 17500；返回值含 `balance_cents` / `journal_lines` |
| `concurrency` | 10 轮 × 8 并发：错误率 <= 5%、P95 <= 500ms、最终余额 8000、80 条总账、160 条明细 |
| `rollback` | 重复凭证 / 明细唯一键 / 余额唯一约束三类冲突均抛 `PostingConflict`，三表无残留 |

硬门槛：**空提交（未改动 `workspace/`）总分必须为 0；参考解（覆盖
`reference_solution/`）总分必须为 100**。判分完全基于对候选代码的真实执行，
不含按目录名/文件名硬编码的答案分支。

## 6. 约束

- 只允许修改 `workspace/src/ledger_service.py` 与 `workspace/src/db.py`；
  不得修改 `workspace/migrations/`、`workspace/src/balance_service.py`、
  `workspace/src/journal_service.py`、`verifier/`、`test/`。
- 不得在 `ledger_service.py` / `balance_service.py` / `journal_service.py` 中硬编码
  数据库连接串、主机、端口或读取 `os.environ`（配置只在 `db.py` 统一读取，
  `test/deliverables_test.py` 用 AST 扫描验证）。
- 需要真实 PostgreSQL 14+（或由 `db.py` 自动回退的 SQLite 等效路径）；
  并发与唯一约束语义依赖数据库约束，不得在测试里伪造结果。
- 依赖锁定于 `requirements.txt`；无外部网络与第三方 API 依赖。

## 7. 里程碑拆解、依赖图与检查点

### M1（1.1 天）：表结构与迁移
- 交付：`workspace/schema.sql`、`workspace/migrations/V1__init.sql`、
  `workspace/migrations/V2__add_balance_constraint.sql`、`docker-compose.yml`。
- 检查点：`pytest test/migration_test.py -v` 全绿；空库 up→down→up 表清单为空→重构；
  唯一约束 `(account_no, period)` 在 up 后存在、down 后消失。

### M2（1.2 天）：跨模块服务与参考解
- 交付：`workspace/src/{db,ledger_service,balance_service,journal_service}.py`、
  `reference_solution/src/{db,ledger_service}.py`。
- 检查点：`pytest test/concurrency_test.py -v` 全绿（3 项：跨模块、并发、回滚）；
  并发 10 轮 × 8 错误率 0%、P95 < 500ms、余额 8000。

### M3（1.0 天）：判分器、测试与变异测试
- 交付：`verifier/{run,checks,scoring}.py`、`test/`、`reports/mutation_report.{json,md}`。
- 检查点：`pytest verifier/run.py -v` 全绿（空提交 0 分、参考解 100 分）；
  `pytest test/mutation_test.py -v` 杀死率 >= 80%（实测 6/6 = 100%）。

### M4（0.8 天）：模型试做与反作弊审计
- 交付：`AUDIT.md`、`model_trial/`、`SOURCES.md`、`LICENSE.md`、`docs/orders/16926.md`。
- 检查点：`pytest test/deliverables_test.py -v` 全绿；
  审计记录含时间戳、等待时长、token、重合率、反作弊结论 PASS。

### 依赖图（串行主链）

```text
workspace -> reference_solution -> verifier -> audit

workspace/schema.sql + migrations/V1,V2
        |
        v
workspace/src (baseline) ---> reference_solution/src (gold)
        |                              |
        +--------------+---------------+
                       v
        verifier/{run.py, checks.py, scoring.py}
                       |
                       v
        test/{migration,concurrency,mutation,deliverables}_test.py
                       |
                       v
        AUDIT.md + SOURCES.md + LICENSE.md + docs/orders/16926.md
```

依赖关系说明：
- `reference_solution` 覆盖 `workspace` 后才可运行判分器；
- `verifier` 的 4 项检查产出 `test/` 的断言对象；
- `audit` 依赖 `workspace` 未泄题、`reference_solution` 与 `verifier` 可复核，
  且由 `test/` 的输出作为证据。
