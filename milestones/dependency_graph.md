# 里程碑依赖图（订单 17387）

```mermaid
graph TD
    M1["M1 建模与迁移<br/>001_up.sql / 001_down.sql / task.md"]
    M2["M2 参考解与判分测试<br/>migrate_and_backfill.py / grader.py / test_pipeline.py"]
    M3["M3 变异测试与里程碑<br/>mutmut / mutation_report.md / plan.md"]
    M4["M4 模型试做与审计交付<br/>model_trial.md / anti_cheat.md / SOURCES.md / docs"]

    M1 --> M2
    M2 --> M3
    M1 --> M4
    M3 --> M4
```

## 子任务依赖（有向边说明）

| 子任务 | 依赖 | 依赖理由 |
| --- | --- | --- |
| M1 建模与迁移 | 无 | 5 表 DDL、唯一约束、NUMERIC(20,4) 与 down 逆序删表是全部后续工作的契约 |
| M2 参考解与判分测试 | M1 | 参考解与判分器必须按 M1 的表结构/口径实现 |
| M3 变异测试与里程碑 | M2 | 变异测试需要可运行的判分测试套件作为基线 |
| M4 模型试做与审计交付 | M1、M3 | 试做基于任务说明与迁移；审计需要变异结果与最终测试输出 |
