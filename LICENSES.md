# 来源与授权说明（订单 17042）

## 1. 交付包自有代码与文档

| 来源 | 范围 | 许可证 | 可商用 | 可改写 | 许可文本路径 |
|---|---|---|---|---|---|
| 本单原创（订单 17042） | `task/`、`reference/solution/`、`task/tests/`、`scripts/`、`reports/`、`docs/orders/17042.md` | MIT | 是 | 是 | [task/LICENSE](task/LICENSE) |

- 以上代码与文档全部为本单原创，未拷贝任何第三方源码或题目答案；参考解为独立编写的 SQL/缓存/API 实现。
- 种子数据（`task/migrations/002_seed.sql`）由 `scripts/generate_seed.py` 使用固定随机种子 `20261223` 确定性生成，全部为虚构值：`TEST-PATIENT-NNN` / `MRN-TEST-NNNN`，不含真实姓名、手机号、证件号、病历号或任何生产数据。生成方式与校验命令：`.venv/bin/python scripts/generate_seed.py --check`。

## 2. 运行时与测试依赖（通过 pip 从 PyPI 安装，未拷贝源码入库）

| 依赖 | 锁定版本 | 许可证 | 可商用 | 可改写 | 许可文本链接/路径 |
|---|---:|---|---|---|---|
| fastapi | 0.115.6 | MIT | 是 | 是 | https://pypi.org/project/fastapi/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| uvicorn[standard] | 0.34.0 | BSD-3-Clause | 是 | 是 | https://pypi.org/project/uvicorn/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| pydantic | 2.10.4 | MIT | 是 | 是 | https://pypi.org/project/pydantic/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| sqlalchemy | 2.0.36 | MIT | 是 | 是 | https://pypi.org/project/SQLAlchemy/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| psycopg[binary] | 3.2.3 | LGPL-3.0 | 是（未修改动态依赖） | 是（按 LGPL-3.0 条款） | https://pypi.org/project/psycopg/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| pytest | 8.3.4 | MIT | 是 | 是 | https://pypi.org/project/pytest/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| httpx | 0.28.1 | BSD-3-Clause | 是 | 是 | https://pypi.org/project/httpx/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |
| numpy | 2.2.1 | BSD-3-Clause | 是 | 是 | https://pypi.org/project/numpy/ ；本地元数据见 `reports/licenses/dependency_licenses.md` |

- 锁定版本：`task/requirements.txt`；本地实际安装的完整依赖版本与许可证元数据见 `reports/licenses/dependency_licenses.md`（由 `scripts/verify_licenses.py` 生成）。
- 所有直接依赖均为 OSI 认可许可证，可商用、可改写；均通过 pip 安装在环境中，未将第三方源码拷贝进本仓库。
- Docker 基础镜像：`python:3.11-slim`（PSF License / Debian 基础组件）、`postgres:14.15-alpine`（PostgreSQL License）；由 `task/environment/Dockerfile` 与 `task/docker-compose.yml` 引用，未重分发镜像内容。

## 3. 第三方素材与购买素材

- 无购买素材、无第三方数据集、无外部图片/音频/模型权重。
- 全部测试数据为 `scripts/generate_seed.py` 与 `task/tests/support.py` 生成的虚构数据。

## 4. 自动核对

```bash
.venv/bin/python scripts/verify_licenses.py
```

脚本会扫描所有源码 import、核对 `task/requirements.txt` 与已安装 dist-info 的许可证元数据、
校验 `LICENSES.md` 是否逐项列出并引用 `task/LICENSE` 与 `reports/licenses/dependency_licenses.md`。
