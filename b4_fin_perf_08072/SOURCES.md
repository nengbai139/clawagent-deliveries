# 来源与授权说明（订单 #17085 · B4 财务中台性能与容量工程）

所有代码、迁移、测试、文档与数据生成逻辑均为本次交付**自行编写**的原创素材；
运行期测试数据由 `test/helpers.py::seed_bulk_ledger()` 按确定性公式生成，全部为虚构数据，
不含真实生产数据、有效凭证、个人隐私或第三方不可改授权内容。

统一许可证：**MIT**（允许修改、再分发、AI 模型训练与评测；许可全文见 `LICENSE.md`）。

| 文件 | 来源 | 许可证 | 可改写/训练/评测 |
|---|---|---|---|
| `TASK.md` | 自写（任务说明） | MIT | 是 |
| `SOURCES.md` | 自写 | MIT | 是 |
| `LICENSE.md` | 自写（MIT 标准文本） | MIT | 是 |
| `AUDIT.md` | 自写（真实试做记录） | MIT | 是 |
| `audit/model_trial_log.json` | 自写（模型 API 真实返回记录） | MIT | 是 |
| `audit/model_trial_input.md` | 自写（模型试做输入记录） | MIT | 是 |
| `audit/model_trial_output.md` | 模型（deepseek-flash）生成，随本任务交付 | MIT | 是 |
| `requirements.txt` | 自写依赖清单（仅声明外部包版本范围） | MIT | 是 |
| `docker-compose.yml` | 自写（PostgreSQL 16 本地编排） | MIT | 是 |
| `pytest.ini` | 自写 | MIT | 是 |
| `workspace/schema.sql` | 自写 DDL | MIT | 是 |
| `workspace/migrations/V1__init.sql` | 自写 DDL/迁移 | MIT | 是 |
| `workspace/migrations/V2__add_balance_index.sql` | 自写迁移（含初始缺陷） | MIT | 是 |
| `workspace/src/__init__.py` | 自写 | MIT | 是 |
| `workspace/src/db.py` | 自写（初始缺陷） | MIT | 是 |
| `workspace/src/models.py` | 自写 | MIT | 是 |
| `workspace/src/ledger_service.py` | 自写（初始缺陷） | MIT | 是 |
| `workspace/src/balance_service.py` | 自写（初始缺陷） | MIT | 是 |
| `workspace/src/cache.py` | 自写（初始缺陷） | MIT | 是 |
| `reference_solution/src/db.py` | 自写（参考解） | MIT | 是 |
| `reference_solution/src/ledger_service.py` | 自写（参考解） | MIT | 是 |
| `reference_solution/src/balance_service.py` | 自写（参考解） | MIT | 是 |
| `reference_solution/src/cache.py` | 自写（参考解） | MIT | 是 |
| `reference_solution/migrations/V2__add_balance_index.sql` | 自写（参考解） | MIT | 是 |
| `verifier/__init__.py` | 自写 | MIT | 是 |
| `verifier/run.py` | 自写 | MIT | 是 |
| `verifier/checks.py` | 自写 | MIT | 是 |
| `test/__init__.py` | 自写 | MIT | 是 |
| `test/config.py` | 自写 | MIT | 是 |
| `test/helpers.py` | 自写（确定性虚构数据生成） | MIT | 是 |
| `test/conftest.py` | 自写 | MIT | 是 |
| `test/migration_test.py` | 自写判分测试 | MIT | 是 |
| `test/cache_test.py` | 自写判分测试 | MIT | 是 |
| `test/concurrency_test.py` | 自写判分测试 | MIT | 是 |
| `test/perf_test.py` | 自写判分测试 | MIT | 是 |
| `test/mutation_test.py` | 自写变异执行器 | MIT | 是 |
| `test/deliverable_test.py` | 自写交付验收标准测试 | MIT | 是 |
| `mutation_report.txt` | 本仓真实运行产物 | MIT | 是 |
| `scripts/ast_config_scan.py` | 自写 AST 阈值扫描 | MIT | 是 |
| `scripts/anti_cheat_audit.py` | 自写反作弊审计 | MIT | 是 |
| `scripts/bench_evidence.py` | 自写实测对比脚本 | MIT | 是 |
| `docs/orders/17085.md` | 自写交付说明 | MIT | 是 |

外部依赖（不随本任务再分发，由 `pip install -r requirements.txt` 获取）：
`psycopg2-binary`（LGPL-3.0 with exceptions）、`pytest`（MIT）、PostgreSQL 16 镜像（PostgreSQL License）。
测试运行期仅使用这些依赖的公开 API，无源码拷贝或修改。