"""HTTP 指标中间件：把每次请求记进 `msp_http_requests_total` 与耗时直方图。

⚠️ **路由标签用「路由模板」而不是真实路径**：
`/api/iam/auth/qr/wecom/callback?state=abc...` 这类真实路径里可能带
一次性票据 ⇒ ① 属于敏感数据；② 每个请求都不同 ⇒ 标签基数爆炸。
实现上读 Starlette 在路由匹配后写进 `scope["route"]` 的模板
（拿不到模板时统一记成 `unmatched`，**绝不回落到原始路径**）。
"""

from __future__ import annotations

import time
from typing import Awaitable
from typing import Callable
from typing import MutableMapping

from app.ops.instrumentation import PlatformMetrics

__all__ = ["MetricsMiddleware"]

Scope = MutableMapping
Message = MutableMapping
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]


class MetricsMiddleware:
    """纯 ASGI 中间件（不引入 BaseHTTPMiddleware，减少额外开销）。"""

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        metrics: PlatformMetrics,
        *,
        skip_paths: tuple[str, ...] = ("/metrics",),
    ) -> None:
        self.app = app
        self.metrics = metrics
        self.skip_paths = skip_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.skip_paths:
            # `/metrics` 自身不计入请求量（否则会自我观测、还会放大延迟分位数）
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_holder: dict[str, int] = {"status": 500}

        async def send_wrapper(message: Message) -> None:
            if message.get("type") == "http.response.start":
                status_holder["status"] = int(message.get("status", 500))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - started
            route = self._route_template(scope)
            self.metrics.observe_http_request(
                method=str(scope.get("method", "GET")),
                route=route,
                status_code=status_holder["status"],
                duration_seconds=duration,
            )

    @staticmethod
    def _route_template(scope: Scope) -> str:
        route = scope.get("route")
        path = getattr(route, "path", None)
        if isinstance(path, str) and path:
            return path
        return "unmatched"
