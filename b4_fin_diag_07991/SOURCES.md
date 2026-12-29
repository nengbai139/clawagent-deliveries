# 来源与授权说明（订单 17004 · 财务中台故障诊断与恢复）

## 1. 原创内容声明

本目录下除下列第三方依赖外，全部任务说明、SQL 迁移、种子数据公式、故障注入代码、
参考解、判分器、测试与文档均为本单原创，版权归交付方所有，按 `LICENSE.md` 的 MIT
License 授权；授权范围覆盖 AI 模型训练与评测，并允许改写加工。

- 数据全部为虚构合成数据：由 `workspace/migrations/V2__seed_data.sql` 中固定
  `generate_series` 公式与固定账户/批次名生成；无真实客户、无真实生产数据、
  无有效凭证、无个人隐私（邮箱/身份证/手机号扫描 `pii_hits=[]`）。
- 未复制、未删改任何第三方开源实现来构造任务；故障（慢查询 N+1、行锁顺序、
  事务半提交、迁移失败）均为本单在自有 schema/服务代码中复现。
- 无需外部账号、SSO、网络服务或密钥；本地口令 `finance_local` 仅用于一次性
  本地 PostgreSQL 集群，非真实凭证。

## 2. 第三方依赖（逐项来源、版本、授权）

| 依赖 | 版本（锁定） | 来源 URL | 许可证 | 用途 | 允许训练/评测/改写 |
|---|---|---|---|---|---|
| Python | 3.11+（实测 3.12.3；Dockerfile `python:3.11-slim`） | https://www.python.org/ | PSF-2.0 | 运行时 | 是（PSF 许可允许） |
| PostgreSQL | 16.16（实测）/ `postgres:16-alpine` | https://www.postgresql.org/ | PostgreSQL License | 数据库与行锁/迁移语义 | 是（PostgreSQL License 允许） |
| psycopg2-binary | 2.9.10 | https://pypi.org/project/psycopg2-binary/ （https://github.com/psycopg/psycopg2） | LGPL-3.0-or-later | PostgreSQL Python 驱动 | 是（LGPL 允许使用与再分发，未修改其源码） |
| pytest | 9.2.0 | https://pytest.org/ （https://github.com/pytest-dev/pytest） | MIT | 判分测试/交付物自检 | 是（MIT 允许） |
| pytest-timeout | 2.4.0 | https://pypi.org/project/pytest-timeout/ （https://github.com/pytest-dev/pytest-timeout） | MIT | 测试超时保护 | 是（MIT 允许） |
| PyYAML | 6.0.5 | https://pyyaml.org/ （https://github.com/yaml/pyyaml） | MIT | 解析 docker-compose.yml 做交付自检 | 是（MIT 允许） |
| Docker / Docker Compose | 引擎（可选，未随仓库分发） | https://www.docker.com/ | Apache-2.0 | 可选拉起 `postgres:16-alpine` 依赖 | 是（Apache-2.0 允许） |

版本锁定文件：`requirements.txt`（`psycopg2-binary==2.9.10`、`pytest==9.2.0`、
`pytest-timeout==2.4.0`、`PyYAML==6.0.5`）；Docker 镜像：`docker-compose.yml` 的
`postgres:16-alpine`、`Dockerfile` 的 `python:3.11-slim`。

## 3. 资产追溯

| 资产 | 位置 | 生成方式 / 来源 | 授权 |
|---|---|---|---|
| 任务说明与里程碑 | `TASK.md` | 本单原创 | MIT |
| 初始 schema 与种子 | `workspace/schema.sql`、`workspace/migrations/V1__init_schema.sql`、`V2__seed_data.sql` | 本单原创 SQL 与公式化虚构数据 | MIT |
| 故障注入 | `workspace/migrations/V3__settlement_integrity.sql`、`workspace/settlement.py` | 本单原创 | MIT |
| 参考解 | `reference_solution/ledger_service.py`、`reference_solution/migrations/V3__fix_settlement.sql`、`.down.sql` | 本单原创 | MIT |
| 判分器与测试 | `verifier/run.py`、`tests/`、`test/mutation_test.py` | 本单原创 | MIT |
| 模型试做与审计 | `audit/ai_trial_raw.json`、`audit/ai_trial.md`、`AUDIT.md`、`audit/anti_cheat_report.json` | 本单运行生成 | MIT |
