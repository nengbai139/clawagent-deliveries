# 来源与授权说明（订单 16926）

## 总体声明

- **数据来源**：本包全部数据均为虚构，由测试/种子代码在运行期生成（虚构账号
  `ACC-1001` / `ACC-CONC-001` / `ACC-RB-*`、虚构凭证号 `V-CROSS-*` / `V-CONC-*` /
  `V-RB-*`、虚构账期 `2026-01`~`2026-03`）。**无真实生产数据、无有效凭证、
  无个人隐私、无真实企业标识**。
- **代码来源**：全部代码与文档为本次订单原创编写；未复制任何第三方开源代码
  或受版权保护素材；不访问外网与第三方 API，不需要仓库权限或密钥。
- **运行依赖（不随包分发）**：Python >= 3.11（实测 3.12.3）、PostgreSQL 14+
  （`postgres:14-alpine` 镜像，本机复核使用同版本语义的 PostgreSQL 16.16）、
  `psycopg2-binary==2.9.9`、`pytest==9.2.0`、`pytest-timeout==2.4.0`、
  `mutmut==3.10.0`（各自遵循其上游许可证：psycopg2-binary LGPL-3.0、pytest MIT、
  pytest-timeout MIT、mutmut BSD-3-Clause、PostgreSQL PostgreSQL License）。
- **授权**：见 `LICENSE.md`（MIT，并额外明确允许 AI 模型训练、评测与改写加工）。

## 逐文件来源清单

| 文件 | 来源 / 生成方式 | 授权 |
| --- | --- | --- |
| `b4_fin_evolve_07913/AUDIT.md` | 原创：模型试做与反作弊审计记录（真实运行数据见 `model_trial/metrics.json`） | MIT（允许 AI 训练/评测/改写） |
| `b4_fin_evolve_07913/LICENSE.md` | 原创：MIT 许可证 + AI 训练评测改写许可 | MIT |
| `b4_fin_evolve_07913/SOURCES.md` | 原创：本来源清单 | MIT |
| `b4_fin_evolve_07913/TASK.md` | 原创：Harbor 任务说明、接口、判分与里程碑 | MIT |
| `b4_fin_evolve_07913/docker-compose.yml` | 原创：PostgreSQL 14 环境编排（端口 55434） | MIT |
| `b4_fin_evolve_07913/requirements.txt` | 原创：依赖版本锁定 | MIT |
| `b4_fin_evolve_07913/pytest.ini` | 原创：pytest 配置 | MIT |
| `b4_fin_evolve_07913/workspace/schema.sql` | 原创：虚构三表初始结构（不含余额唯一约束） | MIT |
| `b4_fin_evolve_07913/workspace/migrations/V1__init.sql` | 原创：建表与基础索引 up/down | MIT |
| `b4_fin_evolve_07913/workspace/migrations/V2__add_balance_constraint.sql` | 原创：余额唯一约束 up/down | MIT |
| `b4_fin_evolve_07913/workspace/src/db.py` | 原创：基线数据库连接/事务封装（含待修缺陷） | MIT |
| `b4_fin_evolve_07913/workspace/src/balance_service.py` | 原创：余额服务（`SELECT ... FOR UPDATE` 行锁） | MIT |
| `b4_fin_evolve_07913/workspace/src/journal_service.py` | 原创：明细双分录服务 | MIT |
| `b4_fin_evolve_07913/workspace/src/ledger_service.py` | 原创：总账过账基线（仅写总账，待演进） | MIT |
| `b4_fin_evolve_07913/reference_solution/src/db.py` | 原创：参考解（事务异常回滚 + 唯一冲突识别） | MIT |
| `b4_fin_evolve_07913/reference_solution/src/ledger_service.py` | 原创：参考解（跨模块过账 + 冲突整单回滚） | MIT |
| `b4_fin_evolve_07913/verifier/__init__.py` | 原创：判分器包初始化 | MIT |
| `b4_fin_evolve_07913/verifier/checks.py` | 原创：4 项检查（迁移/跨模块/并发/回滚） | MIT |
| `b4_fin_evolve_07913/verifier/scoring.py` | 原创：计分汇总（空提交 0 / 参考解 100） | MIT |
| `b4_fin_evolve_07913/verifier/run.py` | 原创：判分入口与 pytest 断言 | MIT |
| `b4_fin_evolve_07913/test/conftest.py` | 原创：测试夹具（参考解覆盖 / B4FIN_SRC） | MIT |
| `b4_fin_evolve_07913/test/migration_test.py` | 原创：迁移 up→down→up 与唯一约束测试 | MIT |
| `b4_fin_evolve_07913/test/concurrency_test.py` | 原创：跨模块/并发/回滚测试 | MIT |
| `b4_fin_evolve_07913/test/mutation_test.py` | 原创：6 变异体（删行/改布尔/改算术/删索引）变异测试 | MIT |
| `b4_fin_evolve_07913/test/deliverables_test.py` | 原创：交付物/审计/来源许可/AST 无硬编码测试 | MIT |
| `b4_fin_evolve_07913/reports/mutation_report.json` | 生成物：`test/mutation_test.py` 真实运行输出 | MIT |
| `b4_fin_evolve_07913/reports/mutation_report.md` | 生成物：`test/mutation_test.py` 真实运行输出 | MIT |
| `b4_fin_evolve_07913/milestones/plan.md` | 原创：M1–M4 里程碑拆解 | MIT |
| `b4_fin_evolve_07913/milestones/dependency_graph.txt` | 原创：串行依赖图（workspace→reference→verifier→audit） | MIT |
| `b4_fin_evolve_07913/milestones/checkpoints.md` | 原创：各里程碑检查点 | MIT |
| `b4_fin_evolve_07913/model_trial/measure.py` | 原创：模型试做重合率/反作弊度量脚本 | MIT |
| `b4_fin_evolve_07913/model_trial/metrics.json` | 生成物：`measure.py` 真实运行输出 | MIT |
| `b4_fin_evolve_07913/model_trial/trial_score.json` | 生成物：`measure.py` 对试做产物的真实判分输出 | MIT |
| `b4_fin_evolve_07913/model_trial/trial_candidate/src/db.py` | 生成物：隔离沙箱模型试做产物（原创实现，非参考解副本） | MIT |
| `b4_fin_evolve_07913/model_trial/trial_candidate/src/ledger_service.py` | 生成物：隔离沙箱模型试做产物（原创实现，非参考解副本） | MIT |

## 文档索引（仓库级）

- `docs/orders/16926.md`：本订单交付说明/README（原创，MIT）。
- 根 `README.md` 的交付索引表新增本订单一行。
