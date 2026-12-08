"""查询预算计数：一次请求里跑了多少条 SQL。

⚠️ **口径（任务书）**：「路由进入到响应序列化期间的全部 SQL（含 IAM）」、
   **按语句数计**（不是返回行数）⇒ ⇒ 用 SQLAlchemy 的 `before_cursor_execute`
   事件计数 ⇒ ⇒ 任何 SQL（包括 IAM 的那条）都算进来。

⚠️ **为什么用 ContextVar 而不是全局变量**：
   - FastAPI 的**同步**接口跑在**线程池**里 ⇒ ⇒ 同一个进程会同时处理多个请求
     ⇒ ⇒ 全局计数器会把 A 请求的 SQL 算到 B 请求头上；
   - ContextVar 让每个请求（每个线程/上下文）各有一份计数器；
   - 需要并发跑多个块时，用 `contextvars.copy_context()` 把**同一个计数器对象**
     带进子线程 ⇒ ⇒ 子线程的 SQL 仍然记在同一个请求头上。
"""

from __future__ import annotations

import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

from sqlalchemy import event
from sqlalchemy.engine import Engine


class QueryCounter:
    """一个请求的 SQL 计数器（线程安全 ⇒ 并发跑块时也能累加）。"""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._count = 0
        self._lock = threading.Lock()

    def increment(self) -> None:
        with self._lock:
            self._count += 1

    @property
    def count(self) -> int:
        with self._lock:
            return self._count

    @property
    def exceeded(self) -> bool:
        return self.count > self.limit


_current: ContextVar[QueryCounter | None] = ContextVar(
    "crm_query_counter", default=None
)


#: 已装过计数器的引擎（弱引用 ⇒ 引擎回收时不会泄漏）
_installed_engines: "weakref.WeakKeyDictionary[Engine, bool]" = weakref.WeakKeyDictionary()


def install_query_counter(engine: Engine) -> None:
    """给引擎装上计数器监听（幂等 ⇒ 同一个引擎装多次也只算一次）。"""
    if engine in _installed_engines:
        return

    @event.listens_for(engine, "before_cursor_execute")
    def _count_statement(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        counter = _current.get()
        if counter is not None:
            counter.increment()

    _installed_engines[engine] = True


@contextmanager
def count_queries(limit: int) -> Iterator[QueryCounter]:
    """在上下文里统计 SQL 条数（退出时计数器失效）。"""
    counter = QueryCounter(limit)
    token = _current.set(counter)
    try:
        yield counter
    finally:
        _current.reset(token)
