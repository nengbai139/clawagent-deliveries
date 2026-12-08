# 企业 360 概览接口 · 本地压测报告（订单 #2935）

> 原始结果 JSON：`benchmark_raw.json`（脚本写出）　脚本：`scripts/benchmark_crm_overview.py`
> 接口：`GET /api/crm/companies/{company_id}/overview`　结果**不缓存**。

## 1. 环境与版本

| 项 | 值 |
|---|---|
| 平台 | Linux-6.8.0-124-generic-aarch64-with-glibc2.39（aarch64，4 核） |
| Python | 3.12.3 |
| FastAPI / SQLAlchemy / httpx | 0.165.2 / 2.1.10 / 0.29.0 |
| 数据库 | **PostgreSQL 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1) on aarch64-unknown-linux-gnu** |
| PostgreSQL 配置 | `max_connections=100`、`shared_buffers=128MB`、`work_mem=4MB` |
| 连接池 | `APP_DB_POOL_SIZE=20` / `APP_DB_MAX_OVERFLOW=20`（每块独立会话 ⇒ 每请求最多 8 个连接） |
| 服务形态 | uvicorn（脚本自己起，`APP_ENV=prod` ⇒ 只校验迁移、不建表），127.0.0.1:8000 |

## 2. 数据规模（全部虚构种子）

- 目标企业 1 家：contacts 3 / memberships 2 / interactions 8 / leads 4 / opportunities 3 / contracts 3 / payments 4；员工 3（admin / sales / viewer）。
- 扩展企业 100 家（`--seed-scale 100`）⇒ 库内企业合计 **101** 家，用于给索引与查询计划加压。

## 3. 压测口径

- 预热 **20** 次（**不计时**）；正式 **5** 轮 × **100** 次/轮，并发 **10**。
- 单次请求 = 一次 HTTP 端到端（走真实 IAM 口令登录拿的 Bearer 令牌）。
- P50 / P95 = **nearest-rank**（升序取第 ⌈ratio·N⌉ 个，**不插值**）。
- **最终 P95 = 5 轮 P95 的中位数**。
- 错误率 =（非预期非 2xx + 请求异常）/ 总请求数。
- 单次请求的 SQL 条数由接口响应头 `X-DB-Queries` 自报，取全程最大值。
- 判定：最终 P95 < 150ms **且** 任一轮 P95 < 150ms **且** 错误率 = 0 **且** 最大查询数 ≤ 10 ⇒ PASS。

## 4. 结果

| 轮次 | 请求数 | 成功 | 错误 | P50 (ms) | **P95 (ms)** | 最大 (ms) | 最小 (ms) | 最大 SQL 条数 |
|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 100 | 0 | 89.940 | **110.153** | 127.554 | 41.597 | 9 |
| 2 | 100 | 100 | 0 | 89.687 | **106.830** | 116.056 | 67.277 | 9 |
| 3 | 100 | 100 | 0 | 87.375 | **107.316** | 114.596 | 39.511 | 9 |
| 4 | 100 | 100 | 0 | 88.630 | **107.144** | 121.167 | 63.610 | 9 |
| 5 | 100 | 100 | 0 | 89.847 | **104.046** | 112.981 | 60.556 | 9 |

- **最终 P95（5 轮中位数）= 107.144 ms**（阈值 150 ms ⇒ **通过**，余量约 43 ms）
- **错误率 = 0.0**（0 / 500）
- **单次请求最大 SQL 条数 = 9**（上限 10）
- 脚本判定：**PASS**（`benchmark_raw.json` 里 `"pass": true`）

## 5. 复现命令

```bash
export DATABASE_URL="postgresql+psycopg://app:app@127.0.0.1:55432/member_space_crm_fresh"
APP_DATABASE_URL="$DATABASE_URL" python -m alembic upgrade head
# 每块独立会话 ⇒ 并发 10 × 每请求最多 8 个连接 ⇒ 显式调大连接池
export APP_DB_POOL_SIZE=20 APP_DB_MAX_OVERFLOW=20
python scripts/benchmark_crm_overview.py \
  --warmup 20 --rounds 5 --requests 100 --concurrency 10 --seed-scale 100 \
  --json benchmark_raw.json
```

脚本会：校验 `alembic_version` 非空 → 写种子 → 起 uvicorn（127.0.0.1:8000）→ 登录 →
预热 → 5 轮计时 → 写 `benchmark_raw.json` 并打印汇总。

## 6. 备注

- 预热与启动**不计时**；每轮独立计时，轮与轮之间不共享连接。
- 结果**不缓存**（每次请求都重新查库）；压测期间未启用任何缓存。
- 每块一个独立会话 ⇒ 每请求最多 8 个连接（IAM/企业 1 + 7 个块各 1）；并发 10 时
  SQLAlchemy 默认 `pool_size=5 + max_overflow=10` 会排队 ⇒ 上表在
  `APP_DB_POOL_SIZE=20` / `APP_DB_MAX_OVERFLOW=20` 下测得（**回滚 = 不设这两个变量**）。
