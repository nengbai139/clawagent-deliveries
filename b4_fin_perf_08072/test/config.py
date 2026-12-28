"""判分阈值与运行参数（全部可通过环境变量覆盖，不硬编码在测试函数里）。"""

from __future__ import annotations

import os


def p95_threshold_ms() -> float:
    return float(os.environ.get("FIN_PERF_P95_MS", "30"))


def concurrent_p95_threshold_ms() -> float:
    return float(os.environ.get("FIN_PERF_CONCURRENT_P95_MS", "100"))


def max_error_rate() -> float:
    return float(os.environ.get("FIN_ERROR_RATE_MAX", "0.002"))


def seed_rows() -> int:
    return int(os.environ.get("FIN_SEED_ROWS", "1000000"))


def concurrency() -> int:
    return int(os.environ.get("FIN_CONCURRENCY", "10"))


def query_rounds() -> int:
    return int(os.environ.get("FIN_QUERY_ROUNDS", "10"))


def max_lock_wait_ms() -> float:
    return float(os.environ.get("FIN_MAX_LOCK_WAIT_MS", "2000"))


def index_name() -> str:
    return os.environ.get("FIN_EXPECTED_INDEX", "idx_ledger_entries_account_posted")