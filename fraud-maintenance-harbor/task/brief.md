# 任务说明 · 风控反欺诈·多轮需求演进的持续维护（Harbor）

## 1. 背景

某消费金融风控团队维护一套 SQLite 规则库与评分引擎。业务需求在 4 轮迭代中持续演进，
每次演进都要求在不破坏旧表结构与旧行为的前提下维护同一套代码。全部数据为虚构种子数据
（`env/seed.py`），不依赖外部账号、网络或生产数据。

任务输入：

- `env/schema.sql`、`env/migrations/`：最终结构与 001/002 两段迁移（up/down）。
- `env/seed.py`：确定性种子数据（固定 `--seed`，覆盖 40 用户 / 8 规则 / 400 交易）。
- `tests/test_scoring.py`：6 类判分场景，每类 10 分，共 60 分。
- `tests/grader.py`：判分入口（默认重复 3 次取中位数，并执行随机化动态探针）。

任务输出：在 `solution/scoring_engine.py` 实现以下接口，并通过 `tests/grader.py` 得 60 分。

## 2. 四轮需求演进

### 第 1 轮 · 规则阈值调整（`apply_rule`）

- 规则存放在 `rules` 表：`rule_id, channel, min_amount_cents, max_amount_cents, risk_weight, active, version`。
- 仅 `active = 1` 的规则参与评分；`channel = '*'` 匹配任意渠道，否则必须与交易 `channel` 精确相等。
- 金额阈值**两端闭区间**：`min_amount_cents <= amount_cents <= max_amount_cents`。
- 返回 `(score, matched_rule_ids)`，`matched_rule_ids` 按 `rule_id` 升序排列。
- 阈值与权重必须从 `rules` 表读取；改表即生效，禁止在代码中硬编码阈值。
- `decision_for_score(score)`：`score >= 60` 为 `reject`，否则 `approve`；分数必须为 0..100 的整数。

### 第 2 轮 · 新增关联特征（`aggregate_risk`）

输入交易 `txn` 为 dict，包含 `txn_id, user_id, amount_cents, channel, merchant_id,
device_id, ip_address, created_at`；`created_at` 为 UTC ISO-8601 字符串（`...Z`）。

- 基础分来自 `apply_rule`。
- 关联特征窗口：同一用户、`created_at` 在 `[当前时间 - window_hours, 当前时间]` 闭区间内，
  且**排除当前 `txn_id`** 的历史交易（默认 `window_hours=24`）。
- 特征得分：
  - 历史交易笔数 `>= 10`：+20
  - 不同 `device_id` 数 `>= 3`（NULL/空串不计）：+15
  - 不同 `merchant_id` 数 `>= 5`：+10
  - 历史金额合计 `>= 5_000_000` 分（¥50,000）：+15
- `total_score = min(100, base_score + feature_score)`；`decision` 按 60 分阈值。
- 返回 dict：`base_score, feature_score, total_score, decision, matched_rules, features`，
  其中 `features = {recent_txn_count, distinct_devices, distinct_merchants, recent_amount_cents}`。

### 第 3 轮 · 并发扣减上限（`insert_transaction` / `check_concurrency_limit`）

- 同一用户的在途（`status = 'pending'`）交易数不得超过 `max_concurrent`（默认 3）。
- `check_concurrency_limit(conn, user_id, max_concurrent=3, txn=None) -> bool`：
  - 必须在 `BEGIN IMMEDIATE` 事务内完成「计数 → 判断 → 可选写入」，保证多连接并发下不超卖。
  - 计数 `>= max_concurrent` 时返回 `False` 且不写入；否则若传入 `txn`，以 `pending` 状态插入后
    返回 `True`。
  - 要求连接为 autocommit（`isolation_level=None`）；若连接已在事务中应抛 `ValueError`。
- `insert_transaction(conn, txn, status='pending')`：重复 `txn_id` 抛
  `DuplicateTransactionError(ValueError)`，不得产生重复行。
- `max_concurrent = 0` 时一律拒绝；负数/非整型/布尔值抛 `ValueError`。

### 第 4 轮 · 审计追溯字段（`write_audit` / `process_transaction`）

- `002_add_audit` 迁移为 `transactions` 增加 `audit_version` 列并创建 `audit_logs` 表。
- `write_audit(conn, txn_id, user_id, rule_id, risk_score, decision, audit_version,
  created_at=None) -> int`：
  - 校验 `decision ∈ {approve, reject}`、`risk_score ∈ [0,100]`、`audit_version >= 0` 整数、
    交易存在且归属 `user_id` 一致；不合法抛 `ValueError`。
  - 写入 `audit_logs` 并同步更新 `transactions.audit_version`，返回 `audit_id`。
  - `created_at` 缺省使用当前 UTC 时间（`...Z`）。
- `default_audit_version(conn)`：取 `active = 1` 规则的最大 `version`，无则 0。
- `process_transaction(conn, txn, max_concurrent=3, audit_version=None, window_hours=24) -> dict`：
  - 原子准入（超限抛 `ConcurrencyLimitError(ValueError)`）→ 聚合评分 → 更新
    `status`（`approved`/`rejected`）→ `write_audit` 写入并回填 `audit_version`。
  - `audit_version=None` 时使用 `default_audit_version(conn)`；`rule_id` 为命中的
    规则 ID 以逗号连接（无命中为 `None`）。

## 3. 判分场景（每类 10 分，共 60 分）

| # | 场景 | 测试函数 | 要点 |
|---|------|----------|------|
| 1 | 规则阈值边界 | `tests.test_scoring::test_rule_threshold_boundaries` | 闭区间、渠道过滤、停用规则、改表生效、非法输入、60 分判定边界 |
| 2 | 关联特征聚合 | `tests.test_scoring::test_aggregate_related_features` | 24h 窗口闭区间、排除当前交易、用户隔离、NULL 设备、100 分封顶 |
| 3 | 空用户零历史 | `tests.test_scoring::test_empty_user_zero_history` | 无历史特征全 0，端到端 approve + 审计 |
| 4 | 重复交易 ID | `tests.test_scoring::test_duplicate_txn_id_rejected` | 重复插入/重复处理抛错，不重复审计 |
| 5 | 同用户并发上限 | `tests.test_scoring::test_concurrent_same_user_cap` | 8 线程同 user 上限 3；另一用户独立上限；0 上限；事务中连接报错 |
| 6 | 审计追溯字段 | `tests.test_scoring::test_audit_trace_fields` | audit_logs 字段、audit_version 回填、默认版本、参数校验、59/60 边界 |

判分口径：

- 每个场景运行 `repeat=3` 次取中位数（全过得 10 分，否则 0 分）。
- 每个场景额外执行一次随机化动态探针（`tests/grader.py::PROBES`）；探针失败则该场景 0 分。
- 测试源码经 SHA-256 冻结（`FROZEN_TEST_HASHES`），改动测试文件 → 总分 0。
- 空文件/缺失参考解 → 直接 0 分。

## 4. 约束与边界

- 不接入真实生产数据；不依赖外部服务；仅使用 Python 标准库 + SQLite + pytest。
- 不得修改 `tests/test_scoring.py`、`tests/dbutil.py`、`tests/conftest.py` 绕过判分；
  不得在解答中硬编码夹具答案（动态探针会检测）。
- 时间戳统一为 UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ`。
- SQLite 版本要求 >= 3.42（`002_add_audit.down.sql` 使用 `ALTER TABLE ... DROP COLUMN`）。
