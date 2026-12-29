# 来源与授权说明（订单 17086 / #08073）

本目录 `b4_fin_perf_08073/` 下全部素材均为本次任务自写代码与虚构生成数据：
- 无真实生产数据、无真实财务账目、无有效凭证、无个人隐私；
- 所有账户号（`ACC-*`）、凭证号（`SEED-*`、`CONC-*`）、测试金额与时间戳
  均由 `verifier/checks.py` 与 `test/` 在运行时虚构生成；
- 无第三方闭源/无权对外交付内容；唯一第三方依赖为开源包 `psycopg2-binary`
  （LGPL-2.1+/BSD 风格，仅作为数据库驱动安装，不随仓库分发）与 `pytest`（MIT），
  以及 `docker-compose.yml` 引用的官方镜像 `postgres:16-alpine`（PostgreSQL License）。
- 授权：本仓库全部文件采用 MIT 许可证，明确允许复制、改写、再分发及用于
  AI 模型训练与评测，详见 `LICENSE.md`。

## 逐文件来源清单

| 文件 | 来源 | 许可证 |
| --- | --- | --- |
| `TASK.md` | 自写任务说明（虚构财务中台场景） | MIT |
| `SOURCES.md` | 自写来源说明 | MIT |
| `LICENSE.md` | 自写 MIT 许可证 + AI 训练/评测授权 | MIT |
| `AUDIT.md` | 自写模型试做与反作弊审计记录（数据真实采集） | MIT |
| `docker-compose.yml` | 自写（引用开源镜像 `postgres:16-alpine`） | MIT |
| `requirements.txt` | 自写依赖清单（开源依赖见上） | MIT |
| `pytest.ini` | 自写测试配置 | MIT |
| `mutation_report.txt` | 由 `test/mutation_test.py` 运行生成（实测结果，虚构输入） | MIT |
| `workspace/src/models.py` | 自写基线代码（无 ORM 数据模型常量） | MIT |
| `workspace/src/cache.py` | 自写基线代码（本地 TTL 缓存） | MIT |
| `workspace/src/db.py` | 自写基线代码（连接与事务封装，含待修缺陷） | MIT |
| `workspace/src/balance_service.py` | 自写基线代码（含待修缺陷） | MIT |
| `workspace/src/ledger_service.py` | 自写基线代码（含待修缺陷） | MIT |
| `workspace/migrations/V1__init.sql` | 自写 schema（虚构表结构） | MIT |
| `workspace/migrations/V2__add_balance_index.sql` | 自写基线迁移（含待修缺陷） | MIT |
| `reference_solution/src/db.py` | 自写参考解 | MIT |
| `reference_solution/src/balance_service.py` | 自写参考解 | MIT |
| `reference_solution/src/ledger_service.py` | 自写参考解 | MIT |
| `reference_solution/migrations/V2__add_balance_index.sql` | 自写参考解迁移 | MIT |
| `verifier/__init__.py` | 自写判分器包声明 | MIT |
| `verifier/checks.py` | 自写判分检查实现（虚构种子数据） | MIT |
| `verifier/run.py` | 自写判分入口与 pytest 断言 | MIT |
| `test/conftest.py` | 自写 pytest 夹具 | MIT |
| `test/migration_test.py` | 自写判分测试（迁移 up→down→up） | MIT |
| `test/concurrency_test.py` | 自写判分测试（并发/唯一约束/批量） | MIT |
| `test/perf_test.py` | 自写判分测试（索引/P95/缓存一致性） | MIT |
| `test/mutation_test.py` | 自写变异测试（6 个算子，四类算子） | MIT |
| `test/deliverables_test.py` | 自写交付物/审计/来源/配置 AST 检查 | MIT |
| `model_trial/measure.py` | 自写度量脚本（重合率/反作弊扫描） | MIT |
| `model_trial/metrics.json` | 由 `model_trial/measure.py` 生成（真实试做数据） | MIT |
| `model_trial/trial_meta.json` | 自写试做时间戳与 token 记录（真实采集） | MIT |
| `model_trial/trial_output.json` | `claude -p --output-format json` 原始输出（真实试做） | MIT |
| `model_trial/trial_candidate/src/models.py` | 模型试做产物（从 workspace 基线保留） | MIT |
| `model_trial/trial_candidate/src/cache.py` | 模型试做产物（从 workspace 基线保留） | MIT |
| `model_trial/trial_candidate/src/db.py` | 模型试做产物（隔离沙箱生成） | MIT |
| `model_trial/trial_candidate/src/balance_service.py` | 模型试做产物（隔离沙箱生成） | MIT |
| `model_trial/trial_candidate/src/ledger_service.py` | 模型试做产物（隔离沙箱生成） | MIT |
| `model_trial/trial_candidate/migrations/V1__init.sql` | 模型试做产物（从 workspace 基线保留） | MIT |
| `model_trial/trial_candidate/migrations/V2__add_balance_index.sql` | 模型试做产物（隔离沙箱生成） | MIT |
