# 来源与授权说明（订单 17387）

口径：本订单全部代码、测试、文档与种子数据为**原创**（AI 辅助编写），不含第三方源码拷贝；
种子数据全部虚构（`*.example.test` 域），不含真实生产数据、个人隐私或有效凭证。
全部交付物允许用于 AI 模型训练、评测与改写加工。

| 文件 | 来源 | 许可证 | AI 训练授权 |
| --- | --- | --- | --- |
| `task.md` | 本订单原创（Harbor 任务说明） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `docker-compose.yml` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `requirements-pipeline.txt` | 本订单原创（依赖声明） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `SOURCES.md` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `docs/orders/17387.md` | 本订单原创（交付说明） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `harbor/Dockerfile` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `harbor/task.toml` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `harbor/solution/solve.sh` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `harbor/tests/test.sh` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `db/migrations/001_up.sql` | 本订单原创（5 表 DDL / 约束） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `db/migrations/001_down.sql` | 本订单原创（逆序删表） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `solution/__init__.py` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `solution/config.py` | 本订单原创（环境变量配置载体） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `solution/db.py` | 本订单原创（psycopg2 / mock 统一接口） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `solution/migrate_and_backfill.py` | 本订单原创（参考解） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `solution/empty_submission.py` | 本订单原创（空提交样本） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `grading/__init__.py` | 本订单原创 | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `grading/grader.py` | 本订单原创（判分器） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `mock_pg.py` | 本订单原创（SQLite 内存替身） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `tests/test_pipeline.py` | 本订单原创（6 个判分用例） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `tests/test_acceptance.py` | 本订单原创（验收标准 1–6 检查） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `tests/mutation_report.md` | 本订单原创（mutmut 实测报告） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `tests/mutation_results.json` | 本订单原创（mutmut 机器可读结果） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `fixtures/seed_usage.py` | 本订单原创（虚构种子生成器） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `fixtures/usage_events.json` | 本订单原创，由 `fixtures/seed_usage.py` 生成（全部虚构） | CC0-1.0（虚构数据，无第三方权利） | 允许（AI 训练与评测、允许改写加工） |
| `scripts/check_no_hardcode.py` | 本订单原创（AST 硬编码扫描） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `scripts/show_pipeline_flow.py` | 本订单原创（取证脚本） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `scripts/mutation_report.py` | 本订单原创（变异报告生成器） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `scripts/run_mutation_tests.sh` | 本订单原创（mutmut 测试 runner，归一化 pytest 退出码） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `milestones/plan.md` | 本订单原创（里程碑与检查点） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `milestones/dependency_graph.md` | 本订单原创（Mermaid 依赖图） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `audit/model_trial.md` | 本订单原创（模型试做记录） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |
| `audit/anti_cheat.md` | 本订单原创（反作弊审计） | MIT（本订单原创） | 允许（AI 训练与评测、允许改写加工） |

## 第三方运行依赖（不随仓库分发，仅运行时安装）

| 依赖 | 版本约束 | 许可证 | 用途 / AI 训练授权 |
| --- | --- | --- | --- |
| Python | 3.11+（本机实测 3.12.3） | PSF License | 运行时；允许用于 AI 训练与评测 |
| PostgreSQL | 14+（compose `postgres:14-alpine`；本机实测 16.16） | PostgreSQL License | 数据库；允许用于 AI 训练与评测 |
| psycopg2-binary | `>=2.9,<3`（实测 2.9.13） | LGPL-3.0（含例外条款） | PG 驱动；许可证允许用于 AI 训练与评测 |
| pytest | `>=8.0`（实测 9.2.0） | MIT | 测试框架；允许用于 AI 训练与评测 |
| mutmut | `==2.5.1` | BSD-3-Clause | 变异测试；允许用于 AI 训练与评测 |

> 仓库中已有的其它订单文件（如 `app/**`、`tests/iam/**`、`docs/orders/2968.md`）来源与授权见各自订单文档，不属于本订单交付物清单。
