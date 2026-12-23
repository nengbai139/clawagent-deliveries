# Harbor 任务包：医疗 EMR · 性能与容量工程（订单 17042）

本目录是 Harbor 格式的可稳定复现任务环境。解题者可见说明见 `task/instruction.md`；
参考解在 `reference/solution/`，判分测试在 `task/tests/`（评测侧）。

## 技术栈

| 项 | 版本/约定 |
|---|---|
| 语言 | Python 3.11+（本地实测 Python 3.12.3；Docker 固定 `python:3.11-slim`） |
| Web 框架 | FastAPI 0.115.6 + Uvicorn 0.34.0 + Pydantic 2.10.4 |
| 数据访问 | SQLAlchemy 2.0.36 Core（无 ORM 依赖） |
| 数据库 | PostgreSQL 14+（`postgres:14.15-alpine`）；本地降级 SQLite 兼容模式 |
| 迁移 | 纯 SQL `task/migrations/001_init.sql` / `002_seed.sql`，runner 记录 `schema_migrations` |
| 测试 | pytest 8.3.4 + httpx 0.28.1 + numpy 2.2.1 |
| 端口 | 应用 `127.0.0.1:8000`（`EMR_PORT`）；PostgreSQL `127.0.0.1:5432` |

## 快速开始（评审复核）

### A. 本地 SQLite 兼容模式（无需 Docker/外网）

```bash
python3 -m venv .venv
.venv/bin/pip install -r task/requirements.txt

# 1) 迁移 up/down/up 空库验证
rm -f /tmp/emr_verify.db
.venv/bin/python task/migrations/runner.py verify --url sqlite+pysqlite:////tmp/emr_verify.db

# 2) 参考解判分（应全绿）
.venv/bin/python scripts/grade.py --submission reference

# 3) 空提交判分（应非零退出）
.venv/bin/python scripts/grade.py --submission empty

# 4) 变异测试（得分 >= 70% 退出 0）
.venv/bin/python scripts/mutation_check.py

# 5) 配置无硬编码 AST 扫描 / 来源授权核对 / 反作弊审计 / 性能基线
.venv/bin/python scripts/check_config_ast.py
.venv/bin/python scripts/verify_licenses.py
.venv/bin/python scripts/anti_cheat_audit.py
.venv/bin/python scripts/benchmark.py
```

### B. Docker Compose（PostgreSQL 14 + 任务容器）

```bash
docker compose -f task/docker-compose.yml up -d --build
# 应用监听 http://127.0.0.1:8000/health
# PostgreSQL 连接串：postgresql+psycopg://emr:emr_local_only@127.0.0.1:5432/emr
curl -s http://127.0.0.1:8000/health
```

容器启动命令会先执行迁移（`python task/migrations/runner.py up --seed`）再启动服务。

## 数据模型与接口

- 表：`patients`（含 `obs_count`、`last_obs_ts`）、`encounters`、`observations`（B-tree 索引
  `idx_observations_patient_id` 与 `idx_observations_patient_observed_at`）。
- 接口：`GET /health`、`GET /api/v1/patients/{id}/summary`、`GET /api/v1/patients/{id}/detail`、
  `POST /api/v1/patients/summaries`、`POST /api/v1/observations`。
- 完整契约与判分口径见 `task/instruction.md`。

## 参数载体与回滚

所有参数只定义在 `task/config.py` 的 `DEFAULTS`，通过环境变量覆盖，修改后重启进程生效。

| 环境变量 | 默认值（回滚值） | 作用 | 生效方式 |
|---|---:|---|---|
| `EMR_DATABASE_URL` | `sqlite+pysqlite:///./emr_local.db` | 数据库连接串 | 重启服务/重新运行测试 |
| `EMR_HOST` | `127.0.0.1` | 监听地址 | 重启服务 |
| `EMR_PORT` | `8000` | 监听端口 | 重启服务 |
| `EMR_CACHE_TTL_SECONDS` | `30` | TTL 缓存秒数；`0` 关闭缓存 | 新进程/重建应用生效 |
| `EMR_CACHE_MAX_ENTRIES` | `1024` | 缓存容量上限（LRU） | 新进程/重建应用生效 |
| `EMR_BATCH_CHUNK_SIZE` | `500` | 批量 IN 分块大小 | 调用/请求时读取 |
| `EMR_RECENT_OBS_LIMIT` | `10` | 详情返回最近观测条数 | 请求时读取 |
| `EMR_PERF_ROUNDS` | `11` | 性能测试总轮数 | 判分进程启动生效 |
| `EMR_PERF_WARMUP_ROUNDS` | `2` | 预热轮数（末 9 轮取中位数） | 判分进程启动生效 |
| `EMR_PERF_P95_BUDGET_MS` | `250` | P95 中位数预算 (ms) | 判分进程启动生效 |
| `EMR_PERF_ERROR_BUDGET` | `0` | 错误率阈值 | 判分进程启动生效 |
| `EMR_PERF_PATIENTS_PER_ROUND` | `20` | 每轮采样请求数 | 判分进程启动生效 |
| `EMR_PERF_BATCH_SIZE` | `120` | 批量摘要请求 id 数 | 判分进程启动生效 |

回滚：删除对应环境变量或显式设回表中默认值并重启即可；AST 扫描命令
`.venv/bin/python scripts/check_config_ast.py` 验证参考解无硬编码配置字面量。

## 判分测试覆盖

| 文件 | 覆盖 |
|---|---|
| `task/tests/test_migration.py` | 全新空库 up/down/up、`schema_migrations` 版本、种子确定性与虚构性 |
| `task/tests/test_query_path.py` | 摘要与独立 SQL oracle 一致、漂移修复、批量 IN 分块与参数上界、详情 2 条 SQL、写入维护 |
| `task/tests/test_cache_layer.py` | TTL 精确边界、TTL=0 关闭、LRU 容量淘汰、失效/清空、配置读取 |
| `task/tests/test_api.py` | 端点契约、404/400/422、缓存命中 0 SQL、写后失效、摘要/详情缓存键不冲突 |
| `task/tests/test_perf.py` | 11 轮取后 9 轮 P95 中位数、错误率、单请求 SQL 上界、1200 id 分块容量 |
| `task/tests/test_empty_submission.py` | 空提交判分非零退出 |
| `task/tests/test_config.py` | 环境变量覆盖与回滚、无硬编码 AST 扫描 |
