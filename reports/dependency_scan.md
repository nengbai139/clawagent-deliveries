# 依赖扫描报告

扫描命令：`python scripts/scan_dependencies.py`（许可证）+ `python -m pip_audit`（OSV 漏洞库）。
运行环境：Python 3.12.3（venv），2026-12-09。结论：**无禁止许可证（GPL/AGPL），无已知漏洞。**

## 1. 直接依赖许可证

| 依赖 | 版本 | 许可证 |
|---|---|---|
| fastapi | 0.165.0 | MIT |
| uvicorn | 0.55.0 | BSD-3-Clause |
| sqlalchemy | 2.1.9 | MIT |
| redis | 8.2.0 | MIT |
| pydantic | 2.14.4 | MIT |
| pytest | 9.2.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| fakeredis | 2.41.0 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| freezegun | 1.5.5 | Apache-2.0 |
| alembic | 1.20.1 | MIT |

原始输出：

```text
fastapi==0.165.0  license=MIT
uvicorn==0.55.0  license=BSD-3-Clause
sqlalchemy==2.1.9  license=MIT
redis==8.2.0  license=MIT
pydantic==2.14.4  license=MIT
pytest==9.2.0  license=MIT
httpx==0.29.0  license=BSD-3-Clause
fakeredis==2.41.0  license=BSD-3-Clause
cryptography==51.0.1  license=Apache-2.0 OR BSD-3-Clause
freezegun==1.5.5  license=Apache-2.0
alembic==1.20.1  license=MIT

直接依赖 11 个；禁止许可证：0 个
```

## 2. 漏洞扫描（pip-audit / OSV）

```text
$ python -m pip_audit --format columns
No known vulnerabilities found
Name                      Skip Reason
------------------------- ----------------------------------------------------------------------------------------
member-space-platform-iam Dependency not found on PyPI and could not be audited: member-space-platform-iam (0.1.0)
```

`member-space-platform-iam` 是本仓库自身（可编辑安装指向本地源码），非第三方依赖，跳过不影响结论。

**结论：无未处理的高危 / 中危项。**
