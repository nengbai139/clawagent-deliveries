# Harbor 任务说明：医疗 EMR · 性能与容量工程

## 业务场景

医院 EMR（电子病历）系统需要在有限容量下提供稳定的患者摘要、批量摘要与最近观测查询。
现有数据库由迁移脚本 `task/migrations/001_init.sql` 定义（SQLite 兼容模式与 PostgreSQL 14+ 通用），
其中 `patients` 表包含容量列 `obs_count`、`last_obs_ts`，`observations` 表在
`(patient_id, observed_at)` 上有 B-tree 索引。

你的任务是实现一套可复现的 EMR 查询服务，使判分测试在**全新空库先迁移再判分**的流程下全部通过。

## 运行环境与约定

- Python 3.11，依赖锁定在 `task/requirements.txt`；数据库支持 PostgreSQL 14+，不可用时降级为 SQLite。
- 配置全部来自环境变量（见 `task/config.py` 的 `DEFAULTS`）：`EMR_DATABASE_URL`、`EMR_HOST`
  （默认 `127.0.0.1`）、`EMR_PORT`（默认 `8000`）、`EMR_CACHE_TTL_SECONDS`（默认 30）、
  `EMR_CACHE_MAX_ENTRIES`（默认 1024）、`EMR_BATCH_CHUNK_SIZE`（默认 500）、
  `EMR_RECENT_OBS_LIMIT`（默认 10）。
- 服务启动后监听 `http://127.0.0.1:8000`，健康检查 `GET /health` 返回 200。
- 本地 SQLite 模式无需任何外部账号或网络；Docker 模式下 PostgreSQL 连接串为
  `postgresql+psycopg://emr:emr_local_only@127.0.0.1:5432/emr`（本地开发占位口令）。

## 需要实现的接口（包结构）

评测通过环境变量 `EMR_SOLUTION_MODULE` 加载实现包（默认参考实现；判分会替换为其他提交）。
你的实现包需包含 `api.py`、`cache_layer.py`、`query_path.py`，并满足：

1. `api.create_app(engine=None, cache=None, settings=None)` 返回 FastAPI 应用；
2. `cache_layer.TTLCache(ttl_seconds=None, max_entries=None, clock=None)` 支持 `get/set/invalidate/clear`、
   命中/未命中/淘汰计数与 `CACHE_MISS` 哨兵；TTL 来自配置，容量有界；
3. `query_path` 提供 `get_patient_summary`、`get_patient_summaries`（支持分块 `chunk_size`）、
   `get_patient_detail`（受 `recent_limit` 限制）、`record_observation`、
   `refresh_patient_summary`、`refresh_all_summaries`。

### HTTP 接口契约

| 方法 | 路径 | 行为 |
|---|---|---|
| GET | `/health` | 200 `{"status": "ok", ...}` |
| GET | `/api/v1/patients/{id}/summary` | 200 返回患者摘要（含 `id/mrn/full_name/birth_date/ward/obs_count/last_obs_ts`）；不存在 404 |
| GET | `/api/v1/patients/{id}/detail` | 200 返回 `{"summary": ..., "recent_observations": [...]}`，最近观测按 `observed_at DESC, id DESC` 排序且条数等于 `EMR_RECENT_OBS_LIMIT`；不存在 404 |
| POST | `/api/v1/patients/summaries` | 请求 `{"patient_ids": [...]}`；200 返回 `{"items": {"<id>": 摘要}, "missing_ids": [...]}`（去重、保序） |
| POST | `/api/v1/observations` | 写入观测并同步维护摘要容量列；201 返回 `{"status": "recorded", "summary": ...}`；患者不存在 404，就诊不存在 400 |

### 正确性约束

- 摘要必须与 `observations` 聚合结果一致：`obs_count = COUNT(*)`，`last_obs_ts = MAX(observed_at)`。
- 写入新观测后摘要立即反映；时间戳早于现有 `last_obs_ts` 时不得回退。
- `refresh_all_summaries` / `refresh_patient_summary` 可修复摘要漂移。

### 性能与容量判分口径

- 性能测试共 11 轮，前 2 轮预热，后 9 轮的 P95 取中位数；P95 用 `numpy.percentile(..., 95, method="linear")`。
- 错误率 = 非 2xx 响应数 / 总请求数，阈值 0。
- `EMR_PERF_P95_BUDGET_MS` 默认 250ms（来自配置，不得硬编码）。
- 单请求 SQL 数上界：单患者摘要与缓存命中 ≤ 1；详情 ≤ 2；批量摘要 ≤ `ceil(n / EMR_BATCH_CHUNK_SIZE)`；
  批量请求按 `EMR_BATCH_CHUNK_SIZE` 分块，单条 SQL 的 `IN` 参数不超过该配置。
- 高频读路径需具备 TTL 缓存（默认 30 秒）、有界容量（默认 1024，LRU 淘汰）及写后失效；
  `EMR_CACHE_TTL_SECONDS=0` 时关闭缓存。

## 数据说明

- 种子数据 `task/migrations/002_seed.sql` 由 `scripts/generate_seed.py` 确定性生成，
  全部为虚构值（`TEST-PATIENT-*` / `MRN-TEST-*`），不含真实患者隐私或生产数据。
- 迁移需支持 `up`（含空库验证）与 `down`（回滚后无残留表）。
