"""空提交：可观测性接口仅保留签名与空壳实现。"""

from __future__ import annotations

LOGGER_NAME = "finobs.observe"


def new_trace_id() -> str:
    return ""


def configure_logging(level=None, stream=None):
    return None


def log_event(event: str, *, trace_id=None, duration_ms=0.0, level: str = "INFO", **fields) -> dict:
    return {}


def compute_p95(samples) -> float:
    return 0.0


def compute_error_rate(failed: int, total: int) -> float:
    return 0.0


class ReconcileMetrics:
    def __init__(self, *args, **kwargs) -> None:
        self.registry = None
        self.window_size = 0

    def record(self, duration_ms: float, *, failed: int, total: int) -> dict:
        return {}

    def snapshot(self) -> dict:
        return {}

    def render(self) -> str:
        return ""


METRICS = ReconcileMetrics()
