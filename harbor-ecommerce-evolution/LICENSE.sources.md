# 来源与授权说明（LICENSE.sources.md）

> 本文件逐项列出 `harbor-ecommerce-evolution/` 中所有素材、代码、数据与运行时依赖的
> 来源与许可证。**全部内容为原创或公开开源依赖，无真实生产数据、有效凭证或个人隐私。**

## 1. 交付物来源与许可证表

| # | 交付物/素材 | 路径 | 来源 | 许可证 | 允许 AI 模型训练 | 允许评测 | 允许改写加工 |
|---|---|---|---|---|---|---|---|
| 1 | 任务说明、里程碑、试做审计、来源说明 | `README.md`、`milestones.md`、`trial-and-audit.md`、`LICENSE.sources.md` | 本项目交付团队原创撰写 | CC BY 4.0 | 是 | 是 | 是（需保留署名） |
| 2 | 参考解（订单/库存/账本/配置/连接重试） | `solution/app.py`、`solution/inventory.py`、`solution/ledger.py`、`solution/config.py`、`solution/db.py`、`solution/__init__.py` | 本项目交付团队原创编写 | MIT | 是 | 是 | 是 |
| 3 | 数据库迁移脚本 | `migrations/001_init.sql`、`migrations/002_add_ledger.sql` | 本项目交付团队原创编写 | MIT | 是 | 是 | 是 |
| 4 | 种子脚本与虚构测试数据 | `seed.py` | 本项目交付团队原创；数据由脚本确定性生成（`@example.test` 虚构邮箱、数值主键） | MIT + CC0-1.0（数据） | 是 | 是 | 是 |
| 5 | 判分测试与测试夹具 | `tests/conftest.py`、`tests/test_*.py` | 本项目交付团队原创编写 | MIT | 是 | 是 | 是 |
| 6 | 迁移运行器、配置 AST 扫描、变异测试 harness、指标测量脚本 | `tools/migrate.py`、`tools/check_no_hardcoded_config.py`、`tools/audit_leakage.py`、`mutation/run_mutations.py`、`scripts/bench_metrics.py`、`trial/run_trial.py`、`trial/prompt.md` | 本项目交付团队原创编写 | MIT | 是 | 是 | 是 |
| 7 | 容器定义 | `Dockerfile`、`docker-compose.yml`、`.dockerignore` | 本项目交付团队原创编写 | MIT | 是 | 是 | 是 |
| 8 | Python 基础镜像 | `python:3.11-slim`（`Dockerfile` 引用） | Docker Official Images 公开仓库（`https://hub.docker.com/_/python`） | PSF-2.0（Python 本体）及镜像内开源组件各自许可证 | 是（不随本仓库再分发） | 是 | 是 |
| 9 | PostgreSQL 16 镜像 | `postgres:16`（`docker-compose.yml` 引用） | Docker Official Images 公开仓库（`https://hub.docker.com/_/postgres`） | PostgreSQL License | 是（不随本仓库再分发） | 是 | 是 |
| 10 | PostgreSQL Python 驱动 | `psycopg2-binary==2.9.13`（`requirements.txt` 引用） | PyPI 官方包（`https://pypi.org/project/psycopg2-binary/`） | LGPL-3.0-or-later（含 psycopg2 链接例外） | 是（不随本仓库再分发） | 是 | 是 |
| 11 | 测试框架 | `pytest==9.2.0`（`requirements.txt` 引用） | PyPI 官方包（`https://pypi.org/project/pytest/`） | MIT | 是（不随本仓库再分发） | 是 | 是 |
| 12 | 测试框架间接依赖（pluggy、iniconfig、packaging、pygments） | 安装 `pytest` 时由 pip 拉取 | PyPI 官方包 | 各自为 MIT / BSD-2-Clause 等宽松许可证 | 是（不随本仓库再分发） | 是 | 是 |

## 2. 无第三方素材声明

- **无外部数据集**：所有用户、商品、订单、库存与账本数据均由 `seed.py` 和测试代码在运行时
  生成，主键固定、内容虚构，不含任何真实个人信息、交易或生产数据。
- **无有效凭证**：连接串中的 `harbor/harbor` 仅为本地 Docker/测试用示例口令，不指向任何
  真实服务；测试不访问外网、不调用支付网关、不需要外部账号或 SSO。
- **无复制代码**：`solution/`、`migrations/`、`tests/`、`tools/`、`mutation/` 全部由本项目
  交付团队原创，未拷贝任何第三方仓库实现。
- **依赖不随仓库分发**：Docker 镜像与 Python 包仅在构建/安装时从公开源拉取，仓库内不包含其
  源代码或二进制；其许可证不限制本交付物的 AI 训练/评测/改写使用。

## 3. 授权可核查性

1. `README.md` §2 目录表列出全部交付文件；`ls -R harbor-ecommerce-evolution` 可逐项对照上表。
2. 仓库内不存在外部下载的压缩包、数据集或二进制文件（`git ls-files` 可复核）。
3. 所有原创内容的许可证（CC BY 4.0 / MIT / CC0-1.0）均明确允许 **AI 模型训练、评测与改写加工**；
   CC BY 4.0 与 MIT 要求保留版权与许可证声明，交付时本文件即作为声明载体。
