# 来源与授权说明

本目录内所有文件均为本单**从零原创撰写**（自建），不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容；
种子数据全部为虚构（见 `workspace/seed_data.sql`）。所有文件允许用于 AI 模型训练与评测，并允许改写加工。
逐文件清单（与 `verifier/check_sources.py` 双向核对，任何未列文件或列而未建文件均判 FAIL）：

| 文件 | 来源 | 许可证 | 允许训练 | 允许改写 |
|------|------|--------|----------|----------|
| `__init__.py` | 原创（本单自建） | MIT | 是 | 是 |
| `TASK.md` | 原创（本单自建） | MIT | 是 | 是 |
| `SOURCES.md` | 原创（本单自建） | MIT | 是 | 是 |
| `workspace/schema.sql` | 原创（本单自建） | MIT | 是 | 是 |
| `workspace/seed_data.sql` | 原创（本单自建，虚构数据） | MIT | 是 | 是 |
| `workspace/seed.py` | 原创（本单自建） | MIT | 是 | 是 |
| `workspace/app.py` | 原创（本单自建，故意含缺陷） | MIT | 是 | 是 |
| `workspace/insecure_utils.py` | 原创（本单自建，故意含缺陷） | MIT | 是 | 是 |
| `workspace/migrations/up.sql` | 原创（本单自建，故意不完整） | MIT | 是 | 是 |
| `workspace/migrations/down.sql` | 原创（本单自建，故意不完整） | MIT | 是 | 是 |
| `reference_solution/app.py` | 原创（本单自建） | MIT | 是 | 是 |
| `reference_solution/secure_lib.py` | 原创（本单自建） | MIT | 是 | 是 |
| `reference_solution/migrations/up.sql` | 原创（本单自建） | MIT | 是 | 是 |
| `reference_solution/migrations/down.sql` | 原创（本单自建） | MIT | 是 | 是 |
| `migration/up.sql` | 原创（本单自建） | MIT | 是 | 是 |
| `migration/down.sql` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/__init__.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/requirements.txt` | 原创（本单自建，仅声明依赖版本） | MIT | 是 | 是 |
| `verifier/run.sh` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/check_sources.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/mutation_test.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/mutation_report.txt` | 原创（本单自建，`mutation_test.py` 运行产物） | MIT | 是 | 是 |
| `verifier/checks/__init__.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/checks/common.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/checks/functional_check.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/checks/security_check.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/checks/migration_check.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/checks/concurrency_check.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/tests/__init__.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/tests/test_security_rules.py` | 原创（本单自建） | MIT | 是 | 是 |
| `verifier/tests/test_acceptance.py` | 原创（本单自建） | MIT | 是 | 是 |
| `milestones/plan.md` | 原创（本单自建） | MIT | 是 | 是 |
| `milestones/deps.mmd` | 原创（本单自建） | MIT | 是 | 是 |
| `milestones/check_milestone.py` | 原创（本单自建） | MIT | 是 | 是 |
| `audit/model_trial_log.md` | 原创（本单自建，运行记录） | MIT | 是 | 是 |
| `audit/anti_cheat_audit.md` | 原创（本单自建，审计记录） | MIT | 是 | 是 |

## 第三方依赖（未随仓库分发，仅通过 `verifier/requirements.txt` 声明）

| 组件 | 版本 | 许可证 | 来源 |
|------|------|--------|------|
| Python | 3.12+ | PSF-2.0 | https://www.python.org/ |
| SQLite | 3.x（标准库 `sqlite3` 内置） | Public Domain | https://www.sqlite.org/ |
| bcrypt | 4.2.0（实测环境 3.2.2，API 兼容） | Apache-2.0 | https://pypi.org/project/bcrypt/ |
| pytest | 8.3.3（实测环境 9.2.0） | MIT | https://pypi.org/project/pytest/ |