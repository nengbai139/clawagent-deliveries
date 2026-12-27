# 任务：支付清结算 · 性能与容量工程（困难）

## 背景

某虚构支付平台的清结算系统需要实现「订单 → 清分 → 结算 → 对账」核心链路。
业务数据全部为虚构测试数据；数据库为 PostgreSQL 15（本仓库 docker-compose 映射到宿主机端口 `55433`）。
你需要实现高并发下正确、幂等的清分与结算服务，并让对账服务能发现四类差异并告警。

## 环境

- 数据库 schema 与种子数据由 `migrations/up.sh` 应用（已在容器启动时自动执行）。
- 提交物放在 `solution/src/`，必须包含以下模块（判分测试按这些模块名与函数名导入）：

| 模块 | 必须导出的接口 | 语义 |
|---|---|---|
| `config.py` | `load_settings()` → 对象含 `database_url`、`clearing_batch_size`、`txn_lock_timeout_ms`、`txn_max_retries` | 从环境变量读取 `DATABASE_URL`、`CLEARING_BATCH_SIZE`、`TXN_LOCK_TIMEOUT_MS`、`TXN_MAX_RETRIES`；不允许在其它模块硬编码连接串/端口/调优参数 |
| `txn_lock.py` | `DuplicateSettlementError`、`LockTimeoutError`、`connect()`、`lock_accounts(cur, account_ids)`、`run_in_transaction(fn, settings=None)` | 事务与锁工具：统一 `lock_timeout`；账户行按 `account_id` 升序 `SELECT ... FOR UPDATE`；未知账户抛 `LookupError`；锁等待超时抛 `LockTimeoutError` |
| `clearing_service.py` | `clear_pending_orders(batch_size=None)` → `{"orders_cleared": int, "total_cents": int, "accounts": {account_id: {"orders": int, "amount_cents": int}}}` | 扫描 `orders.status='pending'`，批量上限取 `batch_size`（校验必须为正整数，非法抛 `ValueError`），每个订单生成一条 `clearing_records`（`order_id` 唯一），订单状态改为 `cleared`；重复调用不得重复清分 |
| `settlement_service.py` | `settle_clearing(clearing_id, idempotency_key)` → `{"settlement_id", "clearing_id", "account_id", "amount_cents"}` | 结算单条清分记录：清分状态改为 `settled`，写 `settlement_records`，账户余额增加结算金额。非法 `clearing_id`（非正整数）或空/全空白 `idempotency_key` 抛 `ValueError`；重复结算（同一 clearing 或同一幂等键）抛 `DuplicateSettlementError`，且余额只入账一次；并发结算同一 clearing 只允许一个成功 |
| `recon_service.py` | `reconcile(account_id=None)` → `list[dict]` | 对账并返回差异告警，同时写入 `reconciliation_alerts`。每项含 `account_id`、`kind`、`clearing_id`、`expected_cents`、`actual_cents`、`detail`。差异类型：`missing_settlement`（`clearing_records.status='settled'` 但无结算记录，expected=清分金额, actual=0）、`amount_mismatch`（清分金额≠结算金额）、`orphan_settlement`（有结算但清分状态≠`settled`，expected=0, actual=结算金额）、`balance_mismatch`（账户余额≠该账户结算合计，expected=结算合计, actual=余额）。`account_id` 指定时只扫描并刷新该账户告警 |

数据库表结构见 `migrations/V1__init_tables.sql`（`accounts` / `orders` / `clearing_records` / `settlement_records` / `reconciliation_alerts`）。
关键唯一约束：`clearing_records.order_id`、`settlement_records.clearing_id`、`settlement_records.idempotency_key`。

## 性能与容量要求

- 同账户并发清分必须串行化且无重复清分记录、无遗漏、无死锁错误（`FOR UPDATE SKIP LOCKED` + 排序行锁）。
- 同账户并发结算同一 clearing 时只有一个事务成功，其余收到 `DuplicateSettlementError`；余额只入账一次。
- 行锁等待超过 `TXN_LOCK_TIMEOUT_MS` 必须快速失败为 `LockTimeoutError`，不能无限阻塞。
- 性能口径（交付报告须记录实测数字）：每轮 7 次取中位数；P95 按升序取第 95 百分位；错误率 = 失败请求 / 总请求；边界场景为并发写同一账户、重复结算请求、对账差异三类。

## 交付与判分

- 判分命令：`sh grading/run.sh`（等价于 `pytest grading/grading_tests.py -q`），共 7 个用例，全部通过输出 `SCORE: 7/7` 与 `PASS`、退出码 0。
- 空提交（`solution/src` 为空目录）必须输出 `SCORE: 0/7` 与 `FAIL`、退出码 1。
- 可在 `solution/tests/` 附带自测；自测不参与判分，但需在全新迁移库上可运行。
