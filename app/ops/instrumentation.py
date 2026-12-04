"""平台标准指标集（**四层指标里「应用层 / 业务层」的应用侧部分**）。

这里定义**应用自己产出**的指标及其标签白名单；基础设施层与中间件层的
指标由 node_exporter / postgres_exporter / redis_exporter 采集（见
`ops/monitoring/`）。

⚠️ **标签白名单是硬约束**：`app/ops/metrics.py` 在注册指标与写值时都会
校验标签名/值 ⇒ 任何想把「用户 ID / 手机号」塞进标签的写法都会在运行
时抛 `LabelSafetyError` ⇒ 规范不是文档里的一句话，而是**跑不起来的代码**。

## 对接点（其它工单怎么把业务指标喂进来）

其它工单（如商机流转、活动报名、AI 工具）**不要自己造指标名**，直接调用
本模块的函数即可（这样指标名、标签白名单只有一处定义）：

    from app.ops.instrumentation import get_metrics

    metrics = get_metrics()             # 进程级默认实例（应用装配时创建）
    metrics.record_event_signup(site_id="site-001")
    metrics.record_ai_tool_call(tool="meeting_summary", result="success")
    metrics.set_ai_review_backlog(queue="knowledge_review", depth=12)

若该工单的服务是**独立进程**（例如工作台后端），在自己进程里
`create_platform_metrics(service="workbench")` 建自己的实例即可 ⇒ 指标名
相同、`service` 标签不同 ⇒ 看板按 `service` 聚合。
"""

from __future__ import annotations

import threading
from typing import Mapping

from app.ops.metrics import Counter
from app.ops.metrics import Gauge
from app.ops.metrics import Histogram
from app.ops.metrics import MetricsRegistry

__all__ = [
    "PlatformMetrics",
    "create_platform_metrics",
    "get_metrics",
    "set_metrics",
    "DEFAULT_SERVICE",
    "HTTP_LABELS",
    "TASK_LABELS",
    "LOGIN_LABELS",
    "OPPORTUNITY_LABELS",
    "AI_TOOL_LABELS",
    "MINIAPP_ERROR_LABELS",
    "QUEUE_LABELS",
]

DEFAULT_SERVICE = "iam"

# 各组指标允许的标签（**白名单**：不在表里的标签名一律注册失败）。
HTTP_LABELS = ("method", "route", "status_class", "service")
TASK_LABELS = ("task", "service")
LOGIN_LABELS = ("method", "result", "service")
EVENT_LABELS = ("channel", "service")
OPPORTUNITY_LABELS = ("from_stage", "to_stage", "service")
AI_TOOL_LABELS = ("tool", "result", "service")
MINIAPP_ERROR_LABELS = ("platform", "error_code", "service")
QUEUE_LABELS = ("queue",)


class PlatformMetrics:
    """平台标准指标集合。"""

    def __init__(
        self,
        registry: MetricsRegistry,
        service: str = DEFAULT_SERVICE,
        version: str = "0.1.0",
        env: str = "unknown",
    ) -> None:
        self.registry = registry
        self.service = service

        # -- 应用层：HTTP ------------------------------------------------
        self.http_requests = registry.counter(
            "msp_http_requests_total",
            "应用 HTTP 请求总数（按方法/路由/状态类别）",
            HTTP_LABELS,
        )
        self.http_request_duration = registry.histogram(
            "msp_http_request_duration_seconds",
            "应用 HTTP 请求耗时（秒），P50/P95/P99 由 PromQL histogram_quantile 计算",
            HTTP_LABELS,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
        )

        # -- 应用层：异步任务 --------------------------------------------
        self.async_task_total = registry.counter(
            "msp_async_task_total",
            "异步任务总数（result=success|failed）",
            ("task", "result", "service"),
        )
        self.async_task_duration = registry.histogram(
            "msp_async_task_duration_seconds",
            "异步任务耗时（秒）",
            TASK_LABELS,
            buckets=(0.05, 0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300),
        )

        # -- 中间件层：队列积压（应用侧读 Redis 队列长度后写入） --------
        self.queue_backlog = registry.gauge(
            "msp_queue_backlog_depth",
            "消息队列积压长度（条）",
            QUEUE_LABELS,
        )

        # -- 业务层 --------------------------------------------------------
        self.business_logins = registry.counter(
            "msp_business_logins_total",
            "登录次数（method=qr|password，result=success|failed）",
            LOGIN_LABELS,
        )
        self.business_event_signups = registry.counter(
            "msp_business_event_signups_total",
            "活动报名次数",
            EVENT_LABELS,
        )
        self.business_opportunity_changes = registry.counter(
            "msp_business_opportunity_status_changes_total",
            "商机状态变更次数（从阶段 → 到阶段）",
            OPPORTUNITY_LABELS,
        )
        self.business_ai_tool_calls = registry.counter(
            "msp_business_ai_tool_calls_total",
            "AI 工具调用次数（tool=工具名，result=success|failed|needs_review）",
            AI_TOOL_LABELS,
        )
        self.business_ai_review_backlog = registry.gauge(
            "msp_business_ai_review_backlog",
            "AI 复核队列积压数（条）",
            ("queue", "service"),
        )
        self.business_miniapp_client_errors = registry.counter(
            "msp_business_miniapp_client_errors_total",
            "小程序前端报错数（按平台与错误码）",
            MINIAPP_ERROR_LABELS,
        )

        # -- 构建信息（低基数） -------------------------------------------
        self.app_info = registry.gauge(
            "msp_app_info",
            "应用构建信息（恒为 1）",
            ("service", "version", "env"),
        )
        self.app_info.set(1.0, {"service": service, "version": version, "env": env})

    # -- 应用层：HTTP ----------------------------------------------------
    def observe_http_request(
        self,
        *,
        method: str,
        route: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        """记录一次 HTTP 请求。

        ⚠️ `route` 必须是**路由模板**（如 `/api/iam/auth/qr/{provider}/start`）
        而不是真实路径 ⇒ 真实路径里可能带 ticket / 手机号 ⇒ 既泄露又高基数。
        """
        status_class = f"{int(status_code) // 100}xx"
        labels = {
            "method": method.upper(),
            "route": route,
            "status_class": status_class,
            "service": self.service,
        }
        self.http_requests.inc(labels=labels)
        self.http_request_duration.observe(duration_seconds, labels=labels)

    # -- 应用层：异步任务 ------------------------------------------------
    def record_async_task(
        self, *, task: str, result: str, duration_seconds: float | None = None
    ) -> None:
        """记录一次异步任务（成功/失败 + 可选耗时）。"""
        self.async_task_total.inc(labels={"task": task, "result": result, "service": self.service})
        if duration_seconds is not None:
            self.async_task_duration.observe(
                duration_seconds, labels={"task": task, "service": self.service}
            )

    # -- 中间件层：队列 --------------------------------------------------
    def set_queue_backlog(self, *, queue: str, depth: int) -> None:
        """写入某个队列的积压长度。"""
        self.queue_backlog.set(float(depth), labels={"queue": queue})

    # -- 业务层 ----------------------------------------------------------
    def record_login(self, *, method: str, success: bool) -> None:
        self.business_logins.inc(
            labels={
                "method": method,
                "result": "success" if success else "failed",
                "service": self.service,
            }
        )

    def record_event_signup(self, *, channel: str = "miniapp") -> None:
        self.business_event_signups.inc(labels={"channel": channel, "service": self.service})

    def record_opportunity_status_change(self, *, from_stage: str, to_stage: str) -> None:
        self.business_opportunity_changes.inc(
            labels={
                "from_stage": from_stage,
                "to_stage": to_stage,
                "service": self.service,
            }
        )

    def record_ai_tool_call(self, *, tool: str, result: str) -> None:
        self.business_ai_tool_calls.inc(
            labels={"tool": tool, "result": result, "service": self.service}
        )

    def set_ai_review_backlog(self, *, queue: str, depth: int) -> None:
        self.business_ai_review_backlog.set(
            float(depth), labels={"queue": queue, "service": self.service}
        )

    def record_miniapp_client_error(self, *, platform: str, error_code: str) -> None:
        self.business_miniapp_client_errors.inc(
            labels={"platform": platform, "error_code": error_code, "service": self.service}
        )

    # -- 渲染 ------------------------------------------------------------
    def render(self) -> str:
        return self.registry.render()


_DEFAULT_METRICS: PlatformMetrics | None = None
_DEFAULT_LOCK = threading.Lock()


def create_platform_metrics(
    *, service: str = DEFAULT_SERVICE, version: str = "0.1.0", env: str = "unknown"
) -> PlatformMetrics:
    """创建一套独立的指标集合（多进程部署时每个进程一份）。"""
    registry = MetricsRegistry()
    return PlatformMetrics(registry, service=service, version=version, env=env)


def get_metrics() -> PlatformMetrics:
    """取进程级默认指标实例（未创建时自动建一份）。"""
    global _DEFAULT_METRICS
    if _DEFAULT_METRICS is None:
        with _DEFAULT_LOCK:
            if _DEFAULT_METRICS is None:
                _DEFAULT_METRICS = create_platform_metrics()
    return _DEFAULT_METRICS


def set_metrics(metrics: PlatformMetrics | None) -> None:
    """替换进程级默认指标实例（测试用）。"""
    global _DEFAULT_METRICS
    with _DEFAULT_LOCK:
        _DEFAULT_METRICS = metrics


def counter_value(counter: Counter, labels: Mapping[str, str]) -> float:
    """便捷读取（测试与自检脚本用）。"""
    return counter.value(labels)
