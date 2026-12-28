# 子任务依赖图

> 编号映射：本图 M0–M3 与 `MILESTONES.md` 同名里程碑对应；本图 M4（判分器）/M5（变异测试）属于 `MILESTONES.md` 的 M4，本图 M6（试做审计）/M7（文档来源）属于 `MILESTONES.md` 的 M5。

```mermaid
flowchart TD
    M0["M0 环境基线<br/>init.sql / docker-compose(55432) / seed.py"]
    M1["M1 Round 1<br/>orders 表 + 状态机"]
    M2["M2 Round 2<br/>order_events 审计"]
    M3["M3 Round 3<br/>sku_inventory 行锁 + UNIQUE"]
    M4["M4 判分器<br/>grade.py / checks / local_fallback"]
    M5["M5 变异测试<br/>mutants/run_mutants.py -> report.json"]
    M6["M6 模型试做 + 反作弊审计<br/>audit/trial_log.json / AUDIT.md"]
    M7["M7 文档与来源<br/>MILESTONES / DEPENDENCY / SOURCES / LICENSE"]

    M0 --> M1
    M1 --> M2
    M2 --> M3
    M1 --> M4
    M2 --> M4
    M3 --> M4
    M4 --> M5
    M4 --> M6
    M5 --> M6
    M2 --> M7
    M3 --> M7
    M6 --> M7
```

| 子任务 | 依赖 | 产物 | 验证命令 |
|---|---|---|---|
| M0 环境基线 | 无 | `env/init.sql`、`env/docker-compose.yml`、`env/seed.py` | `python env/seed.py --round 1 --db local_ecommerce.db` |
| M1 orders | M0 | `reference/migrations/001_*.sql`、`orders.py` | `python grader/grade.py --reference --round 1 --backend sqlite` |
| M2 order_events | M1 | `reference/migrations/002_*.sql`、事件写入 | `python grader/grade.py --reference --round 2 --backend sqlite` |
| M3 sku_inventory | M1, M2 | `reference/migrations/003_*.sql`、`inventory.py` | `python grader/grade.py --reference --round 3 --backend sqlite` |
| M4 判分器 | M1, M2, M3 | `grader/grade.py`、`grader/checks/runner.py`、`grader/local_fallback.py` | `python grader/grade.py --reference --backend sqlite` |
| M5 变异测试 | M4 | `grader/mutants/report.json` | `python grader/mutants/run_mutants.py --backend sqlite` |
| M6 试做与审计 | M4, M5 | `grader/audit/trial_log.json`、`AUDIT.md` | `python -m pytest grader/checks/test_docs_consistency.py -v` |
| M7 文档与来源 | M2, M3, M6 | `MILESTONES.md`、`SOURCES.md`、`LICENSE.md`、`docs/orders/17111.md` | `python -m pytest grader/ -v` |

关键约束顺序：

1. 迁移必须按 `001 -> 002 -> 003` 升序执行、按 `003 -> 002 -> 001` 降序回滚；`002` 的
   `order_events.order_id` 外键依赖 `001` 的 `orders` 主键，`003` 的
   `inventory_reservations` 外键依赖 `001` 与 `003` 自身表。
2. `grade.py --reference --round N` 会应用全部三轮迁移后只运行第 `1..N` 轮判例子集
   （N=1 → 3 个、N=2 → 5 个、N=3 → 9 个），因此里程碑检查点命令不会因后续迁移缺失而假绿。
3. 变异测试与模型试做均依赖 M4 判分器先通过参考解/拒绝空提交。
