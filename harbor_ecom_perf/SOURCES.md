# 来源与授权说明（SOURCES）

## 1. 结论

- 本目录下全部任务说明、环境代码、参考解、判分器、测试、文档与合成数据均为**本单原创**，
  以 MIT 许可证交付（见 `LICENSE.md`），**允许用于 AI 模型训练、评测与改写加工**。
- **不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容**。
- 未复制任何开源项目源码；仅通过 `requirements.txt` 依赖公开包，依赖许可证见 §3。

## 2. 逐文件来源清单

| 文件/目录 | 来源 | 许可证 | 允许训练 | 允许改写 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `TASK.md` | 本单原创 | MIT | 是 | 是 | Harbor 任务说明、口径、阈值 |
| `docker-compose.yml` / `Dockerfile` | 本单原创 | MIT | 是 | 是 | 本地可复现环境定义 |
| `requirements.txt` | 本单原创（仅列版本约束） | MIT | 是 | 是 | 公开依赖清单 |
| `workspace/migration/up.sql` | 本单原创 | MIT | 是 | 是 | 四表 schema |
| `workspace/migration/down.sql` | 本单原创 | MIT | 是 | 是 | 反向迁移 |
| `workspace/migration/seed.sql` | 本单原创 | MIT | 是 | 是 | 合成种子数据（100 虚构用户 / 200 虚构商品） |
| `workspace/src/config.py` | 本单原创 | MIT | 是 | 是 | 环境变量配置 |
| `workspace/src/db.py` | 本单原创 | MIT | 是 | 是 | 基线 SQLAlchemy 引擎 |
| `workspace/src/models.py` | 本单原创 | MIT | 是 | 是 | SQLAlchemy 2.0 模型 |
| `workspace/src/schemas.py` | 本单原创 | MIT | 是 | 是 | Pydantic 请求/响应模型 |
| `workspace/src/redis_client.py` | 本单原创 | MIT | 是 | 是 | Redis 客户端工厂 |
| `workspace/src/main.py` | 本单原创 | MIT | 是 | 是 | FastAPI 应用与 `/health` |
| `workspace/src/api/order.py` | 本单原创 | MIT | 是 | 是 | 基线下单接口（逐条写入、无缓存、默认池） |
| `workspace/tests/conftest.py` | 本单原创 | MIT | 是 | 是 | 工作区测试夹具 |
| `reference_solution/src/api/order.py` | 本单原创 | MIT | 是 | 是 | 参考解（Redis Lua 库存 + 批量写 + 集合更新） |
| `reference_solution/src/db.py` | 本单原创 | MIT | 是 | 是 | 参考解连接池 `pool_size=20` |
| `reference_solution/migration/up.sql` | 本单原创 | MIT | 是 | 是 | 参考解 schema + 覆盖索引 |
| `grader/run.py` | 本单原创 | MIT | 是 | 是 | 判分入口（正确性 + 容量） |
| `grader/config.py` | 本单原创 | MIT | 是 | 是 | 阈值与负载参数（环境变量可覆盖） |
| `grader/locustfile.py` | 本单原创 | MIT | 是 | 是 | Locust 下单压测脚本 |
| `grader/checks/capacity_check.py` | 本单原创 | MIT | 是 | 是 | 容量统计与断言（纯函数 + locust 驱动） |
| `grader/checks/correctness_check.py` | 本单原创 | MIT | 是 | 是 | 正确性检查 |
| `grader/checks/mutation_check.py` | 本单原创 | MIT | 是 | 是 | 变异注入与报告生成 |
| `grader/checks/anti_cheat_check.py` | 本单原创 | MIT | 是 | 是 | 判分器静态反作弊审计 |
| `tests/test_capacity_check.py` | 本单原创 | MIT | 是 | 是 | 容量纯函数单测/变异用例集 |
| `tests/test_grader_contract.py` | 本单原创 | MIT | 是 | 是 | 判分器契约/隔离/审计测试 |
| `tests/test_offline_integration.py` | 本单原创 | MIT | 是 | 是 | 离线集成测试（SQLite + fakeredis，无需外部服务） |
| `mutation_test/report.md` | 本单原创（脚本生成） | MIT | 是 | 是 | 变异测试结果 |
| `MILESTONES.md` | 本单原创 | MIT | 是 | 是 | 里程碑、依赖图、检查点、耗时记录 |
| `model_trial.md` | 本单原创 | MIT | 是 | 是 | 模型试做真实记录 |
| `anti_cheat_audit.md` | 本单原创 | MIT | 是 | 是 | 判分器反作弊审计记录 |
| `SOURCES.md` / `LICENSE.md` | 本单原创 | MIT | 是 | 是 | 来源与授权 |
| `docs/orders/17032.md` | 本单原创 | MIT | 是 | 是 | 订单 17032 交付说明与验收映射 |

### 数据来源

- `workspace/migration/seed.sql` 使用 `generate_series` 生成 100 个 `synthetic-user-*`
  用户与 200 个 `synthetic-product-*` 商品，价格为公式 `1000 + ((product_id * 137) % 5000)`。
- 压测请求的 `order_id` 为随机 UUIDv4，**无任何真实订单号、姓名、手机号、邮箱、支付信息**。
- 所有数据由迁移/种子脚本现场生成，评审无需外部账号、外部数据库或 SSO。

## 3. 第三方依赖（通过 pip / Docker 镜像安装，不随仓库再分发源码）

| 依赖 | 版本 | 许可证 | 用途 |
| --- | --- | --- | --- |
| Python | 3.12（slim 镜像） | PSF License | 运行时 |
| FastAPI | 0.110.0 | MIT | HTTP 框架 |
| Pydantic | 2.6.4 | MIT | 请求/响应校验 |
| Uvicorn | 0.27.1 | BSD-3-Clause | ASGI 服务器 |
| SQLAlchemy | 2.0.29 | MIT | 数据库访问/连接池 |
| psycopg2-binary | 2.9.9 | LGPL-3.0-or-later（psycopg2 例外条款） | PostgreSQL 驱动 |
| redis (redis-py) | 5.0.3 | MIT | Redis 客户端 |
| PostgreSQL | 16 | PostgreSQL License | 数据库镜像 `postgres:16` |
| Redis | 7.0 | BSD-3-Clause（Redis 7.0 上游） | 缓存镜像 `redis:7.0` |
| httpx | 0.27.0 | BSD-3-Clause | 正确性检查 HTTP 客户端 |
| pytest | 8.0.2 | MIT | 测试框架 |
| fakeredis | 2.23.2 | BSD-3-Clause | 离线测试 Redis 替身 |
| locust | 2.20.1 | MIT | 压测工具 |

以上依赖许可证均允许用于训练/评测环境；仓库不修改或再分发其源码。
