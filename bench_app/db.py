"""实验台的引擎与**连接等待探针**（订单 #2982）。

口径（与投标方案一致）：

    **连接等待 = SQLAlchemy checkout 至取到连接**（毫秒）

⇒ 探针把这两段时间分开量：

- `queue_ms`：在连接池队列上**等**的时间（池里没有空闲连接 ⇒ 排队）；
- `create_ms`：**新建**数据库连接（TCP + 认证 + 后端 fork）的时间；
- `total_ms`：`engine.connect()` 整段耗时 = 上面两者之和（+ 少量开销）。

⚠️ **为什么用 header 回传而不是把样本存内存**：压测客户端在同一台机器上，
把等待时间放进**响应头**（`X-DB-Wait-Ms` 等）⇒ 客户端拿到的等待时间与
它自己那次请求一一对应 ⇒ 不用在进程间搬原始样本，也不会把上百万个 float
堆在服务端内存里。
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter
from typing import Iterator

from sqlalchemy import Engine

from app.core.db import build_engine
from bench_app.settings import LabSettings


@dataclass(frozen=True)
class CheckoutTiming:
    """一次 checkout 的耗时拆解（毫秒）。"""

    total_ms: float
    queue_ms: float
    create_ms: float


class PoolProbe:
    """给 SQLAlchemy 的 QueuePool 装一个等待时间探针。

    ⚠️ **实现说明**：SQLAlchemy 2.x 没有「等待开始/结束」的官方事件 ⇒ 这里
    包住连接池内部的两个调用点：

    - `pool._pool.get(...)`：从空闲队列取连接（**排队等待**发生在这里）；
    - `pool._create_connection()`：新建后端连接。

    两个包都只做计时，**不改变行为**；计时结果放在 thread-local 里 ⇒
    每次 checkout 能拿到自己那一笔的拆解。

    ⚠️ **不是 QueuePool（如 SQLite 的 StaticPool）就不装探针** ⇒ 只量总耗时。
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._local = threading.local()
        self._pool = engine.pool
        self._instrumented = hasattr(self._pool, "_pool")
        if self._instrumented:
            self._orig_get = self._pool._pool.get
            self._orig_create = self._pool._create_connection
            self._pool._pool.get = self._timed_get
            self._pool._create_connection = self._timed_create

    def _timed_get(self, *args, **kwargs):  # pragma: no cover —— 只在 QueuePool 上
        start = perf_counter()
        try:
            return self._orig_get(*args, **kwargs)
        finally:
            elapsed = (perf_counter() - start) * 1000.0
            self._local.queue_ms = getattr(self._local, "queue_ms", 0.0) + elapsed

    def _timed_create(self, *args, **kwargs):
        start = perf_counter()
        try:
            return self._orig_create(*args, **kwargs)
        finally:
            elapsed = (perf_counter() - start) * 1000.0
            self._local.create_ms = getattr(self._local, "create_ms", 0.0) + elapsed

    @contextmanager
    def checkout(self) -> Iterator[tuple[object, CheckoutTiming]]:
        """借出一个连接，并给出这次 checkout 的耗时拆解。"""
        self._local.queue_ms = 0.0
        self._local.create_ms = 0.0
        start = perf_counter()
        connection = self.engine.connect()
        total_ms = (perf_counter() - start) * 1000.0
        timing = CheckoutTiming(
            total_ms=total_ms,
            queue_ms=(
                getattr(self._local, "queue_ms", 0.0)
                if self._instrumented
                else 0.0
            ),
            create_ms=(
                getattr(self._local, "create_ms", 0.0)
                if self._instrumented
                else 0.0
            ),
        )
        try:
            yield connection, timing
        finally:
            connection.close()


def build_lab_engine(settings: LabSettings) -> Engine:
    """按实验台配置建引擎（连接池参数来自 env ⇒ 代码里没有候选值字面量）。"""
    return build_engine(settings.database_url, pool_settings=settings.pool)
