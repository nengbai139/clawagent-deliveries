# 各里程碑检查点

每个检查点都与 `verifier/checks/` 下的判分检查一一对应；检查脚本内部再调用 `reference/tests/` 的具体 pytest 用例。

| 里程碑 | 检查点 | 判分检查文件 | 对应 pytest 用例 / 产出 | 通过判据 |
|---|---|---|---|---|
| M1 | 任务说明、env、reference、verifier、附属交付物齐全；TASK.md 含场景/启动步骤/接口定义；里程碑与来源表一致 | `verifier/checks/task_check.py` | `reference/tests/test_migration.py::test_migration_schema_matches_env_init_sql`、`milestones/*`、`SOURCES.md` | 输出 `PASS: task_check` |
| M1 | 空库迁移 up 建表/约束、down 删表且可重复；与 `env/init.sql` 结构一致 | `verifier/checks/migration_check.py` | `reference/tests/test_migration.py`（4 个用例） | 输出 `PASS: migration_check` |
| M2 | 参考解通过全部判分测试（对账、并发、日志、指标、迁移、配置） | `verifier/checks/solution_check.py` | `reference/tests/` 全部 45 个用例 | 输出 `PASS: solution_check` |
| M2 | 结构化 JSON 日志字段 `event`/`trace_id`/`duration_ms`/`timestamp` 完整，拒绝/接受事件正确 | `verifier/checks/log_check.py` | `reference/tests/test_observe_log.py`、`reference/tests/test_reconcile_log.py` | 输出 `PASS: log_check` |
| M2 | 错误率 = 失败批次/总批次，P95 为 nearest-rank 第 95 百分位，Prometheus 指标可渲染 | `verifier/checks/metrics_check.py` | `reference/tests/test_observe_metrics.py`、`reference/tests/test_reconcile_metrics.py` | 输出 `PASS: metrics_check` |
| M2 | 空提交（仅签名）判分失败且退出码非 0 | `verifier/checks/negative_check.py` | `verifier/fixtures/empty_submission/` + `reference/tests/` | 输出 `FAIL (expected): ... exit_code!=0` |
| M3 | mutmut 变异测试存活率 < 15%，产出报告与统计 | `verifier/checks/mutation_check.py` | `mutation/report.md`、`mutation/summary.json`、`mutants/mutmut-cicd-stats.json` | 输出 `PASS: mutation_check` |
| M4 | 模型试做记录（时间戳/输入提示/输出摘要/判分结果）与反作弊审计结论、来源授权一致性 | `verifier/checks/task_check.py` | `model_trial/report.md`、`model_trial/audit.md`、`SOURCES.md`、`LICENSE.md` | 输出 `PASS: task_check` 且文件齐全 |
