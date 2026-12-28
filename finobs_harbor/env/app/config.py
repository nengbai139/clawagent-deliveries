"""运行参数统一从环境变量读取（参数载体：环境变量，无需改代码即可生效/回滚）。"""

from __future__ import annotations

import os

DEFAULT_DATABASE_URL = "postgresql://finobs:finobs@127.0.0.1:55432/finobs"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_P95_WINDOW = 1000
DEFAULT_P95_SLA_MS = 100.0


def database_url() -> str:
    return os.environ.get("FINOBS_DATABASE_URL", DEFAULT_DATABASE_URL)


def log_level() -> str:
    return os.environ.get("FINOBS_LOG_LEVEL", DEFAULT_LOG_LEVEL).upper()


def p95_window_size() -> int:
    raw = os.environ.get("FINOBS_P95_WINDOW", str(DEFAULT_P95_WINDOW))
    value = int(raw)
    if value < 1:
        raise ValueError("FINOBS_P95_WINDOW must be >= 1")
    return value


def p95_sla_ms() -> float:
    raw = os.environ.get("FINOBS_P95_SLA_MS", str(DEFAULT_P95_SLA_MS))
    value = float(raw)
    if value <= 0:
        raise ValueError("FINOBS_P95_SLA_MS must be > 0")
    return value
