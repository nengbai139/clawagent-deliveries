# 里程碑依赖图

节点编号与 `task/milestones.md` 的 M1–M5 一一对应；箭头表示前置依赖方向（`A --> B` 表示 B 依赖 A）。

```mermaid
graph TD
    M1["M1 环境与基线迁移<br/>schema/001/seed"]
    M2["M2 规则引擎与阈值演进<br/>apply_rule"]
    M3["M3 关联特征聚合<br/>aggregate_risk"]
    M4["M4 并发扣减上限<br/>check_concurrency_limit"]
    M5["M5 审计追溯与交付审计<br/>write_audit/migrations/grader/audit"]

    M1 --> M2
    M2 --> M3
    M2 --> M4
    M3 --> M4
    M1 --> M5
    M3 --> M5
    M4 --> M5
```

| 里程碑 | 前置依赖 | 关键产出 |
|--------|----------|----------|
| M1 | 无 | `env/schema.sql`、`env/migrations/001_*`、`env/seed.py`、`env/migrate.py` |
| M2 | M1 | `solution/scoring_engine.py`（`apply_rule`）、`tests/test_scoring.py` |
| M3 | M1, M2 | `solution/scoring_engine.py`（`aggregate_risk`）、`task/brief.md` |
| M4 | M1, M2 | `solution/scoring_engine.py`（`check_concurrency_limit`） |
| M5 | M1, M3, M4 | `env/migrations/002_*`、`tests/grader.py`、`tests/mutation_report.md`、`audit/`、`LICENSE.sources.md` |
