"""压测用的 FastAPI 服务（订单 #2982）。

⚠️ **这是接口桩（mock）**：只提供「读」「写」两类最简业务查询，用来把
**数据库连接池**的行为放大到可测；不实现任何真实业务规则、不含真实数据。

路由：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/healthz` | 存活探针（压测脚本等它起来） |
| GET | `/api/lab/config` | 本进程**生效**的连接池配置（配置核验用） |
| GET | `/api/lab/tenants/{tenant_id}` | 读：按主键查一家虚构会员企业 |
| GET | `/api/lab/records` | 读：按 tenant 查业务记录列表 |
| GET | `/api/lab/record-ids` | 读：取一批记录 id（压测客户端本地随机挑） |
| POST | `/api/lab/records/{record_id}/touch` | 写：更新一条既有记录 |

每个请求都会在响应头里回带**这次请求的连接等待时间**：

- `X-DB-Wait-Ms`：checkout → 取到连接（口径里的「连接等待」）；
- `X-DB-Queue-Wait-Ms`：其中在池队列上排队的部分；
- `X-DB-Create-Ms`：其中新建连接的部分。
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import anyio.to_thread
from fastapi import FastAPI, Query, Response
from sqlalchemy import text

from bench_app.db import PoolProbe, build_lab_engine
from bench_app.settings import LabSettings, load_settings

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
logger = logging.getLogger("bench_app")

# ⚠️ **线程池上限**：FastAPI 的 `def` 路由跑在 anyio 线程池里（默认 40 个令牌）。
#    150 并发分摊到 4 个 worker ⇒ 每个 worker 约 37 个并发请求 ⇒ 默认 40 令牌
#    恰好卡在边上 ⇒ 把它抬到 128，**让连接池而不是线程池成为约束**
#    （否则测出来的是线程池排队，不是连接池排队）。
THREAD_LIMITER_TOKENS = 128

_READ_TENANT_SQL = text(
    "SELECT id, org_id, site_id, name FROM lab_tenants "
    "WHERE id = :id AND deleted_at IS NULL"
)
_READ_RECORDS_SQL = text(
    "SELECT id, title, amount_cents, status FROM lab_records "
    "WHERE tenant_id = :tenant_id AND deleted_at IS NULL "
    "ORDER BY id LIMIT :limit"
)
_READ_IDS_SQL = text(
    "SELECT id FROM lab_records WHERE deleted_at IS NULL ORDER BY id LIMIT :limit"
)
_READ_TENANT_IDS_SQL = text(
    "SELECT id FROM lab_tenants WHERE deleted_at IS NULL ORDER BY id"
)
_WRITE_TOUCH_SQL = text(
    "UPDATE lab_records SET seq = seq + 1, updated_at = now() "
    "WHERE id = :id AND deleted_at IS NULL RETURNING id"
)

# ⚠️ **注入的数据库服务时间**（实验台参数 BENCH_DB_WORK_MS，单位毫秒）：
#    目的是把「应用等数据库」的场景放大到**连接池成为瓶颈**。
#
#    为什么需要它：真实部署里数据库通常在**独立机器**上，查询耗时由业务决定、
#    **不占应用进程的 CPU**；而本实验机（4 核）上应用、压测客户端、数据库
#    **同机**⇒ 若查询都是亚毫秒级，瓶颈会落在 CPU 上 ⇒ 连接池永远等不到
#    排队 ⇒ 调池参数看不出差别（实测：未注入时连接等待均值 ≈ 0.16ms）。
#
#    ⚠️ 这里用 pg_sleep 注入**固定服务时间**（不占 CPU）⇒ 模拟「数据库有富余、
#    但每次查询要等」的情形；**基线与调优两轮用同一个值**（隔离变量）。
#    ⚠️ 绝对耗时**不代表生产**，可比的是**两轮之间的相对差异**与等待时间构成。
_SLEEP_SQL = text("SELECT pg_sleep(:seconds)")


def _db_work(connection, work_ms: int) -> None:
    """在**持有连接**的前提下消耗固定的数据库服务时间。"""
    if work_ms > 0:
        connection.execute(_SLEEP_SQL, {"seconds": work_ms / 1000.0})


def _timing_headers(response: Response, timing) -> None:
    response.headers["X-DB-Wait-Ms"] = f"{timing.total_ms:.3f}"
    response.headers["X-DB-Queue-Wait-Ms"] = f"{timing.queue_ms:.3f}"
    response.headers["X-DB-Create-Ms"] = f"{timing.create_ms:.3f}"


def create_app(settings: LabSettings | None = None) -> FastAPI:
    settings = settings or load_settings(None, os.environ)
    engine = build_lab_engine(settings)
    probe = PoolProbe(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        limiter = anyio.to_thread.current_default_thread_limiter()
        limiter.total_tokens = THREAD_LIMITER_TOKENS
        yield
        engine.dispose()

    app = FastAPI(
        title="会员空间平台 · 连接池压测实验台",
        version="0.1.0",
        description="订单 #2982：数据库连接池与参数调优（接口桩）",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.probe = probe

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, Any]:
        return {"status": "ok"}

    @app.get("/api/lab/config", tags=["ops"])
    def effective_config() -> dict[str, Any]:
        """本进程生效的配置（与 env 文件对照 ⇒ 配置核验）。"""
        pool = engine.pool
        return {
            **settings.public_dict(),
            "worker_index": os.environ.get("BENCH_WORKER_INDEX"),
            "worker_port": os.environ.get("BENCH_WORKER_PORT"),
            # ⚠️ 不同池类型的统计接口不一样（SQLite 的 StaticPool 没有 overflow）
            "pool_checked_in": getattr(pool, "checkedin", lambda: None)(),
            "pool_size_now": getattr(pool, "size", lambda: None)(),
            "pool_overflow_now": getattr(pool, "overflow", lambda: None)(),
        }

    @app.get("/api/lab/tenants/{tenant_id}", tags=["lab"])
    def read_tenant(tenant_id: str, response: Response) -> dict[str, Any]:
        with probe.checkout() as (connection, timing):
            row = connection.execute(_READ_TENANT_SQL, {"id": tenant_id}).mappings().first()
            _db_work(connection, settings.db_work_ms)
        _timing_headers(response, timing)
        if row is None:
            return {"found": False, "tenant_id": tenant_id}
        return {"found": True, **dict(row)}

    @app.get("/api/lab/records", tags=["lab"])
    def read_records(
        response: Response,
        tenant_id: str = Query(default="", description="留空则不过滤"),
        limit: int = Query(default=20, ge=1, le=200),
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if tenant_id:
            sql = _READ_RECORDS_SQL
            params["tenant_id"] = tenant_id
        else:
            sql = text(
                "SELECT id, title, amount_cents, status FROM lab_records "
                "WHERE deleted_at IS NULL ORDER BY id LIMIT :limit"
            )
        with probe.checkout() as (connection, timing):
            rows = connection.execute(sql, params).mappings().all()
            _db_work(connection, settings.db_work_ms)
        _timing_headers(response, timing)
        return {"count": len(rows), "items": [dict(row) for row in rows]}

    @app.get("/api/lab/record-ids", tags=["lab"])
    def read_record_ids(response: Response, limit: int = Query(default=1000, ge=1, le=10000)):
        with probe.checkout() as (connection, timing):
            rows = connection.execute(_READ_IDS_SQL, {"limit": limit}).mappings().all()
        _timing_headers(response, timing)
        return {"ids": [row["id"] for row in rows]}

    @app.get("/api/lab/tenant-ids", tags=["lab"])
    def read_tenant_ids(response: Response):
        with probe.checkout() as (connection, timing):
            rows = connection.execute(_READ_TENANT_IDS_SQL).mappings().all()
        _timing_headers(response, timing)
        return {"ids": [row["id"] for row in rows]}

    @app.post("/api/lab/records/{record_id}/touch", tags=["lab"])
    def write_touch(record_id: str, response: Response) -> dict[str, Any]:
        with probe.checkout() as (connection, timing):
            row = connection.execute(_WRITE_TOUCH_SQL, {"id": record_id}).mappings().first()
            _db_work(connection, settings.db_work_ms)
            connection.commit()
        _timing_headers(response, timing)
        if row is None:
            return {"updated": False, "record_id": record_id}
        return {"updated": True, "record_id": row["id"]}

    logger.info(
        "bench app created: pool_size=%s max_overflow=%s workers=%s",
        settings.pool.pool_size,
        settings.pool.max_overflow,
        settings.api_workers,
    )
    return app


# 启动方式（--factory：让 uvicorn 在**子进程里**再创建应用 ⇒
# 连接池在每个 API 进程内各建一套）：
#   uvicorn bench_app.mock_api:create_app --factory --host 127.0.0.1 --port 18999
#
# ⚠️ **故意不在模块级就建应用**：模块级建应用会让「import 一下这个模块」
#    也要求一整套环境变量 ⇒ 单测里 import 就报错 ⇒ 配置缺失时无法优雅降级。
