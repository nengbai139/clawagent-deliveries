"""/metrics 端点（Prometheus 抓取入口）。

暴露格式：Prometheus exposition text format v0.0.4
（`Content-Type: text/plain; version=0.0.4; charset=utf-8`）。

⚠️ 该端点**只读**，且只输出指标，不输出任何业务数据 ⇒ 抓取端点不会成为
数据泄露面。是否对外开放由部署侧决定（建议只允许监控网段访问）。
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi import Request
from fastapi.responses import PlainTextResponse

router = APIRouter()


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request) -> PlainTextResponse:
    """Prometheus 抓取端点。"""
    metrics_registry = getattr(request.app.state, "metrics", None)
    if metrics_registry is None:  # pragma: no cover —— 装配异常时的兜底
        body = ""
    else:
        body = metrics_registry.render()
    return PlainTextResponse(
        content=body,
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
