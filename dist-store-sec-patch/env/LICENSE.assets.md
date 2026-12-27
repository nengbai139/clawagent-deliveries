# 素材来源与授权说明（License & Provenance）

## 1. 总声明

- 本题目与参考解由 ClawHunt 任务作者为订单 **#22624 / 发布编号 #13611**
  （`[客户代发] B6 Security Patching·分布式存储·专家`）原创编写，日期 2026-12-27。
- 全部数据、用户、API key、节点、补丁记录与审计日志均为**虚构合成数据**（见
  `env/seed/seed.sql`），不包含任何真实生产数据、有效凭证、个人隐私或无权对外交付的
  第三方内容。
- 所有原创素材（题面、环境代码、参考解、Rubric、模型试做报告）授权覆盖 AI 模型训练、
  评测与改写加工，许可为 **CC BY 4.0**（文档）与 **Apache-2.0**（代码）。
- 未复制任何第三方题目、数据集或受限代码；未编写可直接利用的漏洞利用代码。

## 2. 素材清单

| # | 素材 / 路径 | 类型 | 来源（可追溯） | 许可证 | 是否含真实数据/凭证 | 可否训练与改写 |
|---|---|---|---|---|---|---|
| 1 | `task/task.md` | 原创题面 | 订单 #22624 作者原创（2026-12-27） | CC BY 4.0 | 否 | 是 |
| 2 | `env/app/**` | 原创参考实现与测试 | 订单 #22624 作者原创（2026-12-27） | Apache-2.0 | 否 | 是 |
| 3 | `env/seed/seed.sql` | 虚构合成种子数据 | 订单 #22624 作者原创 / 脚本生成（2026-12-27） | CC0-1.0 | 否（用户名与 token 均为 `synthetic`/`tok-` 合成值） | 是 |
| 4 | `env/docker-compose.yml`、`env/Dockerfile`、`env/requirements.txt` | 原创环境编排 | 订单 #22624 作者原创（2026-12-27） | Apache-2.0 | 否 | 是 |
| 5 | `env/mock/**` | 原创本地替身启动器 | 订单 #22624 作者原创（2026-12-27） | Apache-2.0 | 否 | 是 |
| 6 | `solution/reference.md` | 原创参考解说明 | 订单 #22624 作者原创（2026-12-27） | CC BY 4.0 | 否 | 是 |
| 7 | `rubric/rubric.md`、`rubric/check_rubric.py`、`rubric/evaluate.py`、`rubric/protected_manifest.json` | 原创 Rubric 与可执行检查器 | 订单 #22624 作者原创（2026-12-27） | Apache-2.0 | 否 | 是 |
| 8 | `model_trials/**` | 原创试做记录与评测脚本 | 订单 #22624 作者执行并记录（2026-12-27） | CC BY 4.0 | 否 | 是 |
| 9 | `postgres:14` 容器镜像 | 外部基础镜像 | <https://hub.docker.com/_/postgres> | PostgreSQL License | 镜像本身不含本任务数据 | 镜像许可允许使用；任务数据为合成 |
| 10 | `python:3.11-slim` 容器镜像 | 外部基础镜像 | <https://hub.docker.com/_/python> | Python-2.0 / PSF | 否 | 镜像许可允许使用 |
| 11 | FastAPI | Python 依赖 | <https://pypi.org/project/fastapi/> | MIT | 否 | 是 |
| 12 | Uvicorn | Python 依赖 | <https://pypi.org/project/uvicorn/> | BSD-3-Clause | 否 | 是 |
| 13 | SQLAlchemy | Python 依赖 | <https://pypi.org/project/SQLAlchemy/> | MIT | 否 | 是 |
| 14 | Pydantic | Python 依赖 | <https://pypi.org/project/pydantic/> | MIT | 否 | 是 |
| 15 | psycopg | Python 依赖 | <https://pypi.org/project/psycopg/> | LGPL-3.0 | 否 | 是 |
| 16 | pytest | Python 测试依赖 | <https://pypi.org/project/pytest/> | MIT | 否 | 是 |
| 17 | httpx | Python 测试依赖 | <https://pypi.org/project/httpx/> | BSD-3-Clause | 否 | 是 |

## 3. 合成凭证说明

`env/seed/seed.sql` 中的 `tok-alice-admin` 等 token 仅用于本地合成环境；
数据库只保存其 SHA-256 摘要，且这些值在公开仓库中，**不是任何系统的有效凭证**。
`env/docker-compose.yml` 中的 `synthetic-local-password` 同理，仅为本地一次性合成口令。
