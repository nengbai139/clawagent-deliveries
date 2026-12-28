# 里程碑拆解与检查点

> 编号映射：本文件里程碑为 M0–M5（M4 = 判分器与变异测试，M5 = 过程文档与交付审计）；`DEPENDENCY.md` 把判分器、变异测试、试做审计、文档来源细分为 M4–M7 子节点，映射关系：DEPENDENCY M4→MILESTONES M4、M5→M4、M6→M5、M7→M5。

环境基线（实测）：Python 3.12.3（CPython）、pytest 8.3.5、SQLite 3.45.1、PostgreSQL 16.16、
psycopg 3.3.11、tiktoken（cl100k_base）。所有命令均在 `ecommerce-evolution-harbor/` 目录下执行；
`--backend sqlite` 为无 Docker 时的同构兜底，PostgreSQL 16 结果单独标注。

## 里程碑 M0 · 环境与种子

- 交付：`env/init.sql`（仅 `orders(order_id)` 骨架）、`env/docker-compose.yml`（`55432:5432`）、
  `env/seed.py`（`--round 1|2|3`，确定性虚构数据）。
- 完成判据：初始库只有 `orders(order_id)`；`seed.py --help` 退出码 0；端口与 `TASK.md` DSN 一致。
- 检查点命令与实测输出：
  ```text
  $ python env/seed.py --round 1 --db /tmp/seedtest/seed.db
  seeded round=1 db=/tmp/seedtest/seed.db counts={'orders': 6, 'order_events': 0, 'sku_inventory': 0}
  $ python env/seed.py --round 3 --db /tmp/seedtest/seed.db
  seeded round=3 db=/tmp/seedtest/seed.db counts={'orders': 10, 'order_events': 10, 'sku_inventory': 4}
  ```
  重复执行 `--round 3` 输出 `counts={'orders': 0, 'order_events': 0, 'sku_inventory': 0}`（幂等）。
- 时间预算：0.5 天。

## 里程碑 M1 · Round 1 基础订单表与状态机

- 交付：`reference/migrations/001_orders_baseline.{up,down}.sql`、`reference/api/orders.py`
  （`create_order` / `transition_order` / 校验 / 状态机）。
- 依赖：M0（初始骨架）。
- 完成判据：`orders` 六列 + `CHECK(qty>0)` / `CHECK(unit_price_cents>=0)` / status 枚举；
  非法入参 `ValidationError`、非法迁移 `InvalidTransitionError`、未知订单 `OrderNotFoundError`。
- 检查点命令与实测输出（2026-12-28，SQLite 3.45.1）：
  ```text
  $ python grader/grade.py --reference --round 1 --backend sqlite
  PASS [r1_migrations_present] round=1 3 migration pairs present (rounds [1, 2, 3])
  PASS [r1_schema_orders] round=1 orders schema + CHECK constraints verified
  PASS [r1_order_lifecycle] round=1 order creation/validation/state machine verified
  TARGET=reference TOTAL=3 PASSED=3 FAILED=0 RESULT=PASS
  ```
- 时间预算：0.5 天。

## 里程碑 M2 · Round 2 订单事件审计

- 交付：`reference/migrations/002_order_events.{up,down}.sql`、`orders.py` 的
  `_append_event`（`create_order` 写 `NULL -> pending`、`transition_order` 在订单行锁内
  取 `MAX(event_seq)+1` 追加事件、失败迁移整体回滚）。
- 依赖：M1（`order_events.order_id` 外键引用 `orders`）。
- 完成判据：主键 `(order_id, event_seq)`、`event_seq>=1`、外键与 `to_status` CHECK；
  成功操作写事件、失败操作订单/库存/事件数均不变。
- 检查点命令与实测输出（2026-12-28，SQLite 3.45.1）：
  ```text
  $ python grader/grade.py --reference --round 2 --backend sqlite
  PASS [r1_migrations_present] round=1 3 migration pairs present (rounds [1, 2, 3])
  PASS [r1_schema_orders] round=1 orders schema + CHECK constraints verified
  PASS [r1_order_lifecycle] round=1 order creation/validation/state machine verified
  PASS [r2_schema_order_events] round=2 order_events schema + PK/FK/CHECK constraints verified
  PASS [r2_audit_events] round=2 append-only audit events verified (create + transitions + rollback)
  TARGET=reference TOTAL=5 PASSED=5 FAILED=0 RESULT=PASS
  ```
- 时间预算：0.75 天。

## 里程碑 M3 · Round 3 库存行锁与唯一约束并发控制

- 交付：`reference/migrations/003_sku_inventory.{up,down}.sql`、`reference/api/inventory.py`
  （`seed_inventory` / `reserve_inventory` / `release_inventory` / `get_inventory`）、
  `orders.py` 在 `pending -> paid` 同事务预占、`paid -> cancelled` 释放。
- 依赖：M1（订单外键）、M2（审计事件在失败时回滚）。
- 完成判据：`sku_inventory` / `inventory_reservations` 约束齐全；12 并发支付
  （库存 100，每单 15，共 12 单）成功 6 单、失败 6 单均为 `InsufficientStockError`，
  终态 `available=10 reserved=90`；`down` 后回到 `init.sql` 骨架。
- 检查点命令与实测输出（2026-12-28，SQLite 3.45.1 兜底；PostgreSQL 16.16 同样 `TOTAL=9 PASSED=9 FAILED=0`）：
  ```text
  $ python grader/grade.py --reference --round 3 --backend sqlite
  PASS [r1_migrations_present] round=1 3 migration pairs present (rounds [1, 2, 3])
  PASS [r1_schema_orders] round=1 orders schema + CHECK constraints verified
  PASS [r1_order_lifecycle] round=1 order creation/validation/state machine verified
  PASS [r2_schema_order_events] round=2 order_events schema + PK/FK/CHECK constraints verified
  PASS [r2_audit_events] round=2 append-only audit events verified (create + transitions + rollback)
  PASS [r3_schema_inventory] round=3 sku_inventory / inventory_reservations schema + constraints verified
  PASS [r3_inventory_lifecycle] round=3 inventory reserve/release/idempotency/atomic-rollback verified
  PASS [r3_concurrent_no_oversell] round=3 12 concurrent pays: 6 succeeded, 6 InsufficientStockError, available=10 reserved=90
  PASS [migrations_rollback] round=3 rolled back 3 migrations to init.sql skeleton
  TARGET=reference TOTAL=9 PASSED=9 FAILED=0 RESULT=PASS

  $ python grader/grade.py --reference --backend postgres --dsn postgresql://harbor:harbor_local_dev_pw@localhost:55432/ecommerce
  PASS [r3_concurrent_no_oversell] round=3 12 concurrent pays: 6 succeeded, 6 InsufficientStockError, available=10 reserved=90
  PASS [migrations_rollback] round=3 rolled back 3 migrations to init.sql skeleton
  TARGET=reference TOTAL=9 PASSED=9 FAILED=0 RESULT=PASS
  ```
- 时间预算：1.0 天。

## 里程碑 M4 · 判分器与变异测试

- 交付：`grader/grade.py`、`grader/checks/runner.py`、`grader/local_fallback.py`；
  空提交失败判例；参考解通过判例；`grader/mutants/run_mutants.py` 与 `grader/mutants/report.json`。
- 依赖：M1–M3（判例覆盖三轮行为）。
- 完成判据：
  - `python grader/grade.py --empty --backend sqlite` → 退出码 1，`TOTAL=9 PASSED=0 FAILED=9`。
  - `python grader/grade.py --reference --backend sqlite` → 退出码 0，`TOTAL=9 PASSED=9 FAILED=0`。
  - 变异得分 `0.9565`（22 killed / 1 survived，阈值 0.85），存活项 `inventory_skip_for_update`
    已注明合理性（见 `grader/mutants/README.md`）。
- 检查点命令与实测输出：
  ```text
  $ python grader/mutants/run_mutants.py --backend sqlite
  TOTAL=23 KILLED=22 SURVIVED=1 SCORE=0.9565 THRESHOLD=0.85
  ```
- 时间预算：0.75 天。

## 里程碑 M5 · 过程文档与交付审计

- 交付：`DEPENDENCY.md`、`AUDIT.md`、`SOURCES.md`、`LICENSE.md`、`grader/audit/trial_log.json`、
  `grader/checks/test_*.py`（8 个 pytest 用例）。
- 依赖：M1–M4。
- 完成判据：模型试做日志时间戳/时长/token 与 `AUDIT.md` 一致；反作弊审计通过；
  `python -m pytest grader/ -v` 8 passed；`SOURCES.md` 覆盖 `ecommerce-evolution-harbor/` 全部文件。
- 检查点：`python -m pytest grader/ -v` → `8 passed`。
- 时间预算：0.5 天。

工期合计 2.5 天（与投标方案 §4 一致），不含修订轮。
