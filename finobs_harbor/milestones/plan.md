# 里程碑拆解（4 个里程碑）

本任务按 Harbor 交付物拆成 4 个里程碑，依赖关系见 `dependency_graph.dot`，逐里程碑检查点见 `checkpoints.md`。

## M1 · 环境搭建与故障基线（1.0 天）

- 子任务 M1.1：编写 `env/docker-compose.yml`（PostgreSQL 16、端口 55432、健康检查、挂载 `init.sql`，seed 容器执行 `seed.py`）。
- 子任务 M1.2：编写 `env/init.sql`（`ledger_entry` 唯一约束 + 账期 CHECK；`ledger_raw` 暂存表）。
- 子任务 M1.3：编写 `env/seed.py`（固定随机种子 20260812；4 合法 / 3 跨期 / 2 重复批次 / 2 历史批次）。
- 子任务 M1.4：给出故障基线 `env/app/ledger_svc.py`、`env/app/main.py`、`env/app/config.py` 与 `TASK.md`（场景、启动步骤、接口定义、验收判据）。

产出：`env/`、`TASK.md`。退出条件：`docker compose up -d` 后 `seed.py` 输出固定统计，`verifier/checks/task_check.py` 通过。

## M2 · 参考解与判分测试（1.2 天）

- 子任务 M2.1：实现 `reference/app/ledger_svc.py`（账期/跨期/重复批次校验、先查后写 + 唯一约束冲突捕获、对账结果字段）。
- 子任务 M2.2：实现 `reference/app/observe.py`（JSON 行日志、trace_id、duration_ms、错误率、nearest-rank P95、Prometheus 指标）。
- 子任务 M2.3：编写 `reference/migrations/0001_init.up.sql` / `.down.sql`（与 `env/init.sql` 结构一致）。
- 子任务 M2.4：编写 `reference/tests/` 共 45 个 pytest 用例（对账正确性、并发、日志、指标、迁移、AST 硬编码扫描、配置参数）。
- 子任务 M2.5：编写 `verifier/` 七个检查脚本与 `verifier/fixtures/empty_submission/` 空提交反例。

产出：`reference/`、`verifier/`。退出条件：`solution_check`、`migration_check`、`log_check`、`metrics_check` 通过，`negative_check` 输出 `FAIL (expected)`。

## M3 · 变异测试与质量验证（0.5 天）

- 子任务 M3.1：配置 `reference/pyproject.toml` 的 mutmut 参数（source_paths=`app`，also_copy=`tests/`、`migrations/`）。
- 子任务 M3.2：执行 `mutmut run` 并导出 `mutants/mutmut-cicd-stats.json`；目标存活率 < 15%。
- 子任务 M3.3：生成 `mutation/report.md` 与 `mutation/summary.json`（含 killed/total/survived/存活率）。

产出：`mutation/`、`verifier/checks/mutation_check.py`。退出条件：存活率低于 15%，`mutation_check` 输出 PASS。

## M4 · 模型试做、反作弊审计与合规材料（0.3 天）

- 子任务 M4.1：在隔离副本中按 `TASK.md` 进行模型试做，记录时间戳、输入提示、输出摘要、耗时与判分结果（`model_trial/report.md`）。
- 子任务 M4.2：执行反作弊审计（公网方案检索、代码查重、来源核对）并给出结论（`model_trial/audit.md`）。
- 子任务 M4.3：编写 `SOURCES.md`（逐文件来源/许可证/训练与改写授权）与 `LICENSE.md`。
- 子任务 M4.4：撰写交付说明 `docs/orders/17325.md` 并在根 `README.md` 索引表追加一行。

产出：`model_trial/`、`SOURCES.md`、`LICENSE.md`、`docs/orders/17325.md`。退出条件：`task_check` 交叉校验通过，全部检查 PASS。
