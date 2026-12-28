# 来源与授权说明（SOURCES.md）

## 1. 总声明

- 本交付物 `finobs_harbor/` 的全部代码、测试、判分脚本、任务说明与数据均为本次交付原创编写，不复制任何第三方题目、开源实现或商业素材。
- 全部业务数据（账号 `ACCT-*`、虚构金额、批次 `B-*`、账期 `2026-*`）均由 `env/seed.py` 以固定随机种子 `20260812` 生成，**不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容**。
- 授权覆盖 AI 模型训练、微调、评测与改写加工；原创部分采用 MIT 许可证（见 `LICENSE.md`），允许修改与再分发。
- 第三方依赖（PostgreSQL 16 镜像、Python 3.12、psycopg、prometheus-client、pytest、mutmut）仅通过 `env/docker-compose.yml` 与 `requirements.txt` 引用，不随仓库再分发，许可证见 `LICENSE.md`。

## 2. 逐文件来源与授权表

| 文件 | 来源 | 许可证 / 授权 | AI 训练与评测 | 可否改写加工 |
|---|---|---|---|---|
| `TASK.md` | 本次交付原创 | MIT | 允许 | 允许 |
| `LICENSE.md` | 本次交付原创 | MIT | 允许 | 允许 |
| `SOURCES.md` | 本次交付原创 | MIT | 允许 | 允许 |
| `.gitignore` | 本次交付原创 | MIT | 允许 | 允许 |
| `env/docker-compose.yml` | 本次交付原创 | MIT | 允许 | 允许 |
| `env/init.sql` | 本次交付原创 | MIT | 允许 | 允许 |
| `env/seed.py` | 本次交付原创（虚构数据，固定种子 20260812） | MIT | 允许 | 允许 |
| `env/app/__init__.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `env/app/config.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `env/app/ledger_svc.py` | 本次交付原创（故障基线） | MIT | 允许 | 允许 |
| `env/app/main.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/app/__init__.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/app/config.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/app/ledger_svc.py` | 本次交付原创（参考解） | MIT | 允许 | 允许 |
| `reference/app/main.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/app/observe.py` | 本次交付原创（参考解） | MIT | 允许 | 允许 |
| `reference/migrations/0001_init.up.sql` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/migrations/0001_init.down.sql` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/pyproject.toml` | 本次交付原创（mutmut / pytest 配置） | MIT | 允许 | 允许 |
| `reference/requirements.txt` | 本次交付原创（仅列第三方包名与版本） | MIT | 允许 | 允许 |
| `reference/tests/__init__.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/conftest.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_concurrency.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_config_ast.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_deliverables.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_migration.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_observe_log.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_observe_metrics.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_reconcile_log.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_reconcile_metrics.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `reference/tests/test_reconciliation.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/run.sh` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/requirements.txt` | 本次交付原创（仅列第三方包名与版本） | MIT | 允许 | 允许 |
| `verifier/checks/_common.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/task_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/solution_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/migration_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/log_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/metrics_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/mutation_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/checks/negative_check.py` | 本次交付原创 | MIT | 允许 | 允许 |
| `verifier/fixtures/empty_submission/app/__init__.py` | 本次交付原创（空提交反例） | MIT | 允许 | 允许 |
| `verifier/fixtures/empty_submission/app/ledger_svc.py` | 本次交付原创（空提交反例） | MIT | 允许 | 允许 |
| `verifier/fixtures/empty_submission/app/observe.py` | 本次交付原创（空提交反例） | MIT | 允许 | 允许 |
| `mutation/report.md` | 本次交付真实运行 mutmut 3.10.0 生成 | MIT | 允许 | 允许 |
| `mutation/summary.json` | 本次交付真实运行 mutmut 3.10.0 生成 | MIT | 允许 | 允许 |
| `model_trial/report.md` | 本次交付模型试做记录（真实运行） | MIT | 允许 | 允许 |
| `model_trial/audit.md` | 本次交付反作弊审计记录 | MIT | 允许 | 允许 |
| `milestones/plan.md` | 本次交付原创 | MIT | 允许 | 允许 |
| `milestones/dependency_graph.dot` | 本次交付原创 | MIT | 允许 | 允许 |
| `milestones/checkpoints.md` | 本次交付原创 | MIT | 允许 | 允许 |

## 3. 第三方依赖来源

| 依赖 | 来源 | 许可证 | 使用方式 |
|---|---|---|---|
| PostgreSQL 16 | https://www.postgresql.org/ | PostgreSQL License | Docker 镜像 `postgres:16`，运行时拉取 |
| Python 3.12 | https://www.python.org/ | PSF-2.0 | `python:3.12-slim` 镜像与本地解释器 |
| psycopg 3.3.11 | https://www.psycopg.org/ | LGPL-3.0-only | pip 安装，未随仓库分发 |
| prometheus-client 0.27.0 | https://github.com/prometheus/client_python | Apache-2.0 AND BSD-2-Clause | pip 安装，未随仓库分发 |
| pytest 9.2.0 | https://pytest.org/ | MIT | pip 安装，仅测试 |
| mutmut 3.10.0 | https://github.com/boxed/mutmut | BSD-3-Clause | pip 安装，仅变异测试 |

## 4. 核对结论

上述逐文件表覆盖 `finobs_harbor/` 下全部交付文件（由 `verifier/checks/task_check.py` 自动扫描校验），全部来源可追溯、授权允许 AI 模型训练/评测及改写加工，与 `model_trial/audit.md` 的审计结论一致。
