# 里程碑拆解、依赖图与检查点（milestones.md）

> 本文件按 **迁移层 → 事务层 → 追溯层 → 并发与性能层** 四层拆解任务。
> 每个检查点都给出可直接复跑的命令（在 `harbor-ecommerce-evolution/` 目录下执行，
> PostgreSQL 16 监听 `127.0.0.1:55432`，连接串见 `README.md` §3）。

## 1. 依赖图（Mermaid）

```mermaid
graph TD
    M1["M1 迁移层<br/>001_init.sql + 002_add_ledger.sql<br/>空 schema up/down + 确定性 seed"]
    M2["M2 事务层<br/>solution/app.py + inventory.py<br/>订单/库存同事务、失败整体回滚"]
    M3["M3 追溯层<br/>solution/ledger.py<br/>membership_seq + prev_ledger_id 链路"]
    M4["M4 并发与性能层<br/>行锁 / 20 并发 / 50 次写接口 P95(第48位)"]
    C1["检查点 C1<br/>test_migration.py"]
    C2["检查点 C2<br/>test_txn.py (提交+回滚)"]
    C3["检查点 C3<br/>test_ledger.py"]
    C4["检查点 C4<br/>并发扣减 + 写接口 P95"]

    M1 --> C1
    M1 --> M2
    M2 --> C2
    M2 --> M3
    M3 --> C3
    M3 --> M4
    C2 --> C4
    C3 --> C4
    M4 --> C4
```

依赖关系说明：

- **M1 迁移层** 是唯一的基础层：没有表结构，事务层无法运行；
- **M2 事务层** 依赖 M1：订单/库存写入口需要 `users` / `products` / `inventory` / `orders`；
- **M3 追溯层** 依赖 M2：账本追加必须与订单写入处于同一事务，否则链路会与订单漂移；
- **M4 并发与性能层** 依赖 M2 与 M3：行锁、并发扣减、P95 采样必须建立在完整的事务与账本语义之上。

## 2. 里程碑明细与检查点

### M1 迁移层

- **范围**：`migrations/001_init.sql`（`users`/`products`/`inventory`/`orders`）、
  `migrations/002_add_ledger.sql`（`ledger_entries`、`users.membership_seq`、
  `orders.ledger_id`、外键与唯一约束）、`tools/migrate.py`、`seed.py`。
- **前置依赖**：无（PostgreSQL 16 可用即可）。
- **交付判定**：空 schema 执行 Up 后 5 张业务表全部存在；执行 Down 后全部消失；
  `seed.py` 连续执行两次得到相同快照。
- **检查点 C1 命令**：

  ```bash
  python -m pytest tests/test_migration.py -v
  ```

- **预期输出（实测）**：

  ```text
  tests/test_migration.py::test_migration_up_creates_all_tables_and_down_drops_them PASSED
  tests/test_migration.py::test_seed_is_repeatable_and_deterministic PASSED
  2 passed
  ```

### M2 事务层

- **范围**：`solution/app.py::create_order`、`solution/inventory.py::reserve_stock`、
  `solution/db.py::run_transaction`、`solution/config.py`。
- **前置依赖**：M1（表结构、外键与 `CHECK (on_hand >= 0)`）。
- **交付判定**：正常订单在同一事务内完成「扣库存 + 写订单 + 写账本 + 回写
  `orders.ledger_id`」；未知用户（外键失败）、库存不足、非正数量、商品不存在均完整回滚，
  库存/订单/账本/`users.membership_seq` 无残留变化。
- **检查点 C2 命令**：

  ```bash
  python -m pytest tests/test_txn.py -v -k "commits or rolls_back"
  ```

- **预期输出（实测）**：

  ```text
  tests/test_txn.py::test_create_order_commits_order_inventory_and_ledger_atomically PASSED
  tests/test_txn.py::test_create_order_rolls_back_all_modules_on_failure PASSED
  2 passed, 1 deselected
  ```

### M3 追溯层

- **范围**：`solution/ledger.py::append_entry`。
- **前置依赖**：M2（订单与账本同事务；`orders.ledger_id` 回写）。
- **交付判定**：同一用户每次下单产生递增 `membership_seq`（从 1 连续递增），
  `prev_ledger_id` 首条为 NULL、后续严格指向上一条；订单 `ledger_id` 与账本条目 1:1；
  `users.membership_seq` 与账本头部一致；损坏的头部序列（`users.membership_seq != 最新条目的 seq`）
  会被 `LedgerChainError` 拒绝。
- **检查点 C3 命令**：

  ```bash
  python -m pytest tests/test_ledger.py -v
  ```

- **预期输出（实测）**：

  ```text
  tests/test_ledger.py::test_ledger_chain_links_and_sequence_are_complete PASSED
  tests/test_ledger.py::test_concurrent_same_user_orders_keep_ledger_chain_linear PASSED
  tests/test_ledger.py::test_append_entry_rejects_corrupted_head_sequence PASSED
  3 passed
  ```

### M4 并发与性能层

- **范围**：`inventory.py` 的库存行级锁、`ledger.py` 的用户行锁、
  `config.py` 的 P95 口径（50 次升序第 48 位）与错误率/正确率阈值。
- **前置依赖**：M2（事务回滚与重试）与 M3（同用户账本链路线性）。
- **交付判定**：
  - 20 个线程并发扣减库存 10：恰好 10 成功、10 次 `InsufficientStock`、0 个意外异常，
    最终库存 0；
  - 同用户 10 并发下单：`membership_seq` 连续 1..10 且 `prev_ledger_id` 单链；
  - 50 次写接口耗时升序第 48 位（`ordered[47]`）≤ `ECOM_P95_MAX_MS`（默认 2000 ms），
    错误率 ≤ 0.05、正确率 ≥ 0.95。
- **检查点 C4 命令**：

  ```bash
  python -m pytest tests/test_inventory.py tests/test_txn.py -v -k "concurrent or latency or decrement"
  ```

- **预期输出（实测）**：

  ```text
  tests/test_inventory.py::test_decrement_to_zero_succeeds_then_next_fails PASSED
  tests/test_inventory.py::test_concurrent_decrements_never_oversell PASSED
  tests/test_txn.py::test_write_latency_p95_is_within_config_limit PASSED
  3 passed, 3 deselected
  ```

- **最终门禁（变异测试）**：

  ```bash
  python -m mutation.run_mutations
  ```

  预期输出（实测）：`mutation_score=100.00% killed=31/31`，明细见 `mutation-report.md`。

## 3. 检查点一致性约定

- 检查点命令都在 `harbor-ecommerce-evolution/` 目录执行；
- 数据库连接串默认 `postgresql://harbor:harbor@127.0.0.1:55432/harbor_test`，也可通过
  `ECOM_DATABASE_URL` 覆盖（Docker 内由 compose 注入 `db:5432`）；
- 每个检查点自建独立 schema 并在结束时清理，可重复执行，不依赖前序检查点留下的数据。
