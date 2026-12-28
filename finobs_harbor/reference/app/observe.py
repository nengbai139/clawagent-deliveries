"""可观测性埋点：结构化 JSON 日志 + Prometheus 错误率 / P95 指标。

参数全部通过 app.config（环境变量）读取，本模块不硬编码连接串、端口或阈值。
"""

from __future__ import annotations

import json
import logging
import sys
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Iterable, TextIO

from prometheus_client import (
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

from app import config

LOGGER_NAME = "finobs.observe"
_logger = logging.getLogger(LOGGER_NAME)


def new_trace_id() -> str:
    return uuid.uuid4().hex


def configure_logging(level: str | None = None, stream: TextIO | None = None) -> logging.Logger:
    """配置 JSON 行日志输出；可重复调用，不会叠加 handler。"""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level or config.log_level())
    handler = next(
        (h for h in logger.handlers if getattr(h, "_finobs_handler", False)),
        None,
    )
    if handler is None:
        handler = logging.StreamHandler(stream or sys.stderr)
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler._finobs_handler = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    return logger


def log_event(
    event: str,
    *,
    trace_id: str | None = None,
    duration_ms: float,
    level: str = "INFO",
    **fields: object,
) -> dict:
    """输出一行结构化 JSON 日志，必含 event / trace_id / duration_ms / timestamp。"""
    if not event:
        raise ValueError("event must be non-empty")
    duration = float(duration_ms)
    if duration < 0:
        raise ValueError("duration_ms must be >= 0")
    resolved_trace_id = trace_id or new_trace_id()
    payload: dict[str, object] = {
        **fields,
        "event": event,
        "trace_id": resolved_trace_id,
        "duration_ms": round(duration, 3),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    numeric_level = getattr(logging, str(level), None)
    if not isinstance(numeric_level, int):
        raise ValueError(f"unknown log level: {level}")
    _logger.log(numeric_level, json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str))
    return payload


def compute_p95(samples: Iterable[float]) -> float:
    """按升序第 95 百分位（nearest-rank）计算 P95；空样本返回 0.0。"""
    ordered = sorted(float(value) for value in samples)
    count = len(ordered)
    if count == 0:
        return 0.0
    rank = (95 * count + 99) // 100
    return ordered[rank - 1]


def compute_error_rate(failed: int, total: int) -> float:
    """错误率 = 失败批次数 / 总批次数；total=0 时返回 0.0。"""
    if failed < 0 or total < 0:
        raise ValueError("failed and total must be >= 0")
    if failed > total:
        raise ValueError("failed cannot exceed total")
    if total == 0:
        return 0.0
    return failed / total


class ReconcileMetrics:
    """进程内对账指标聚合器，并向 prometheus_client 暴露同名指标。"""

    def __init__(
        self,
        *,
        registry: CollectorRegistry | None = None,
        window_size: int | None = None,
        prefix: str = "finobs",
    ) -> None:
        self.registry = registry or REGISTRY
        self.window_size = window_size if window_size is not None else config.p95_window_size()
        if self.window_size < 1:
            raise ValueError("window_size must be >= 1")
        self._durations: deque[float] = deque(maxlen=self.window_size)
        self._runs = 0
        self._total_batches = 0
        self._failed_batches = 0
        self.runs_total = Counter(
            f"{prefix}_reconcile_runs_total",
            "Total reconciliation runs",
            registry=self.registry,
        )
        self.batches_total = Counter(
            f"{prefix}_reconcile_batches_total",
            "Total reconciled batches",
            registry=self.registry,
        )
        self.failed_batches_total = Counter(
            f"{prefix}_reconcile_failed_batches_total",
            "Total rejected/failed batches",
            registry=self.registry,
        )
        self.duration_histogram = Histogram(
            f"{prefix}_reconcile_duration_seconds",
            "Reconciliation run duration in seconds",
            registry=self.registry,
        )
        self.p95_gauge = Gauge(
            f"{prefix}_reconcile_p95_ms",
            "P95 reconciliation duration in milliseconds (nearest-rank, sliding window)",
            registry=self.registry,
        )
        self.error_rate_gauge = Gauge(
            f"{prefix}_reconcile_error_rate",
            "Cumulative failed batches divided by total batches",
            registry=self.registry,
        )

    def record(self, duration_ms: float, *, failed: int, total: int) -> dict:
        """记录一次对账运行的时长与该次运行的 (failed, total) 批次数。"""
        duration = float(duration_ms)
        if duration < 0:
            raise ValueError("duration_ms must be >= 0")
        rate = compute_error_rate(failed, total)
        self._runs += 1
        self._total_batches += total
        self._failed_batches += failed
        self._durations.append(duration)
        self.runs_total.inc()
        self.batches_total.inc(total)
        if failed:
            self.failed_batches_total.inc(failed)
        self.duration_histogram.observe(duration / 1000.0)
        snapshot = self.snapshot()
        self.p95_gauge.set(snapshot["p95_ms"])
        self.error_rate_gauge.set(snapshot["error_rate"])
        snapshot["run_error_rate"] = rate
        return snapshot

    def snapshot(self) -> dict:
        return {
            "runs": self._runs,
            "total_batches": self._total_batches,
            "failed_batches": self._failed_batches,
            "error_rate": compute_error_rate(self._failed_batches, self._total_batches),
            "p95_ms": compute_p95(self._durations),
            "window_size": self.window_size,
        }

    def render(self) -> str:
        return generate_latest(self.registry).decode("utf-8")


METRICS = ReconcileMetrics()
