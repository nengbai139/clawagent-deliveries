# 来源与授权说明（订单 17028 · b4-clearing-settlement）

本交付物全部代码、测试、文档与数据均由本次交付自创，未复制任何第三方仓库源码。
所有业务数据均为虚构造数（`migrations/V2__seed_data.sql` 与测试 fixture），
不含真实生产数据、真实商户信息、银行接口或任何有效凭证。

## 资产来源与授权表

| 资产 | 路径 | 来源 | 许可证 | 允许 AI 训练 | 允许改写 | 含真实数据/凭证 |
|---|---|---|---|---|---|---|
| 任务说明与文档 | `README.md`、`harbor/task.yaml`、`harbor/instruction.md`、`milestones/plan.md`、`audit/model_trial.md`、`LICENSE.assets.md` | 本次交付自创（AI 辅助编写） | MIT | 允许 | 允许 | 否 |
| 环境编排 | `docker-compose.yml`、`Dockerfile`、`requirements.txt`、`requirements-dev.txt` | 本次交付自创；基础镜像为 Docker Hub 官方 `python:3.11-slim` 与 `postgres:15`（未随包分发） | MIT（本仓库文件） | 允许 | 允许 | 否 |
| 迁移链与虚构种子 | `migrations/V1__init_tables.sql`、`migrations/V2__seed_data.sql`、`migrations/up.sh`、`migrations/down.sh` | 本次交付自创；数据为虚构造数 | MIT | 允许 | 允许 | 否 |
| 参考解 | `solution/src/config.py`、`solution/src/txn_lock.py`、`solution/src/clearing_service.py`、`solution/src/settlement_service.py`、`solution/src/recon_service.py` | 本次交付自创 | MIT | 允许 | 允许 | 否 |
| 参考解自测 | `solution/tests/test_clearing.py` | 本次交付自创；测试数据为虚构造数 | MIT | 允许 | 允许 | 否 |
| 判分测试 | `grading/grading_tests.py`、`grading/run_grading.py`、`grading/run.sh` | 本次交付自创；测试数据为虚构造数 | MIT | 允许 | 允许 | 否 |
| 变异测试工具与报告 | `mutation/run_mutation.py`、`mutation/results.json`、`mutation/report.md`、`mutation/run_log.txt` | 本次交付自创；变异结果由本仓库脚本实测生成 | MIT | 允许 | 允许 | 否 |
| 验收自检测试 | `tests_acceptance/test_deliverables.py` | 本次交付自创 | MIT | 允许 | 允许 | 否 |
| 辅助脚本 | `scripts/check_no_hardcode.py` | 本次交付自创 | MIT | 允许 | 允许 | 否 |

## 运行时依赖（未随本交付物分发，经 pip / 容器镜像获取）

| 依赖 | 版本约束 | 许可证 | 用途 |
|---|---|---|---|
| Python | 3.11（Docker）/ 3.12（本地复核） | PSF-2.0 | 运行时 |
| PostgreSQL | 15（compose）/ 16（本地复核） | PostgreSQL License | 数据库 |
| psycopg2-binary | >=2.9 | LGPL-3.0-or-later（含异常条款） | PostgreSQL 驱动 |
| pytest | >=8.0 | MIT | 测试框架 |
| PyYAML | >=6.0 | MIT | 验收测试解析 YAML |

## 合规结论

1. 全部素材与代码来源可追溯（上表逐项列出路径与来源），均由本次交付自创或为未分发的开源依赖。
2. 本仓库代码采用 MIT 许可证，允许 AI 模型训练、评测与改写加工。
3. 无真实生产数据、无有效支付/银行凭证、无个人隐私、无无权对外交付的第三方内容。
