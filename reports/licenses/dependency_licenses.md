# 已安装依赖许可证清单（由 scripts/verify_licenses.py 从 dist-info 元数据生成）

| 包 | 许可证（SPDX/Classifier） | 主页/许可链接 | 是否可商用 | 是否可改写 |
|---|---|---|---|---|
| fastapi | MIT License | https://pypi.org/project/fastapi/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| httpx | BSD License | https://pypi.org/project/httpx/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| numpy | BSD License | https://pypi.org/project/numpy/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| psycopg | GNU Lesser General Public License v3 (LGPLv3) | https://pypi.org/project/psycopg/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| pydantic | MIT | https://pypi.org/project/pydantic/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| pytest | MIT License | https://pypi.org/project/pytest/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| sqlalchemy | MIT License | https://pypi.org/project/SQLAlchemy/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |
| uvicorn | BSD License | https://pypi.org/project/uvicorn/ | 是（OSI 认可/宽松或弱 copyleft，未修改分发） | 是（按许可证条款） |

## 源码 import → 依赖映射

| 顶层 import | 发行包 | 许可证 | 扫描到的源文件（截断） |
|---|---|---|---|
| fastapi | fastapi | MIT License | `reference/solution/api.py, reports/audit/baseline_attempt/baseline_solution/api.py, scripts/benchmark.py, task/empty_sub` |
| numpy | numpy | BSD License | `scripts/benchmark.py, task/tests/test_perf.py` |
| pydantic | pydantic | MIT | `reference/solution/api.py, reports/audit/baseline_attempt/baseline_solution/api.py` |
| pytest | pytest | MIT License | `task/tests/conftest.py, task/tests/test_empty_submission.py, task/tests/test_query_path.py` |
| sqlalchemy | sqlalchemy | MIT License | `reference/solution/api.py, reference/solution/query_path.py, reports/audit/baseline_attempt/baseline_solution/api.py, re` |
| uvicorn | uvicorn | BSD License | `reference/solution/serve.py` |
