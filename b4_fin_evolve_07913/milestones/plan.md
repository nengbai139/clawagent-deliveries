# 里程碑拆解（订单 16926）

| 里程碑 | 工期 | 交付物 | 完成定义（DoD） |
| --- | --- | --- | --- |
| M1 表结构与迁移 | 1.1 天 | `workspace/schema.sql`、`workspace/migrations/V1__init.sql`、`workspace/migrations/V2__add_balance_constraint.sql`、`docker-compose.yml` | 空库 up→down→up 成功；三表及 `(account_no, period)` 唯一约束存在；down 后无表 |
| M2 跨模块服务与参考解 | 1.2 天 | `workspace/src/{db,ledger_service,balance_service,journal_service}.py`、`reference_solution/src/{db,ledger_service}.py` | 跨模块过账（总账+余额+双分录明细）、行锁并发 10 轮×8、唯一约束整单回滚全部通过 |
| M3 判分器、测试与变异测试 | 1.0 天 | `verifier/{run,checks,scoring}.py`、`test/{migration,concurrency,mutation,deliverables}_test.py`、`reports/mutation_report.{json,md}` | `verifier` 空提交 0 分/参考解 100 分；变异测试 6 个变异体杀死率 >= 80% |
| M4 模型试做与反作弊审计 | 0.8 天 | `AUDIT.md`、`model_trial/`、`SOURCES.md`、`LICENSE.md`、`docs/orders/16926.md` | 模型试做记录含时间戳/等待时长/token/重合率；反作弊结论 PASS；来源与 MIT 授权齐全 |

总工期：4.1 天（与 `TASK.md` §7 一致）。依赖关系见 `milestones/dependency_graph.txt`，
逐项检查点见 `milestones/checkpoints.md`。
