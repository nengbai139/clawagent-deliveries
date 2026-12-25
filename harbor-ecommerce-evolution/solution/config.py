"""Single carrier for every runtime parameter of the reference solution.

All tunables live here and are loaded from ``ECOM_*`` environment variables.
No other solution module embeds a DSN, a timeout, a retry count or a
percentile rank (see ``tools/check_no_hardcoded_config.py``).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Sequence

DEFAULT_DATABASE_URL = "postgresql://harbor:harbor@127.0.0.1:55432/harbor_test"


def _read_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _read_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


@dataclass(frozen=True)
class Config:
    database_url: str = DEFAULT_DATABASE_URL
    statement_timeout_ms: int = 3000
    lock_timeout_ms: int = 2000
    max_retries: int = 3
    retry_backoff_seconds: float = 0.02
    p95_sample_size: int = 50
    p95_rank: int = 48  # 1-based rank in ascending order => index 47
    p95_max_ms: float = 2000.0
    max_error_rate: float = 0.05
    min_correctness: float = 0.95

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            database_url=os.environ.get("ECOM_DATABASE_URL", cls.database_url),
            statement_timeout_ms=_read_int("ECOM_STATEMENT_TIMEOUT_MS", cls.statement_timeout_ms),
            lock_timeout_ms=_read_int("ECOM_LOCK_TIMEOUT_MS", cls.lock_timeout_ms),
            max_retries=_read_int("ECOM_MAX_RETRIES", cls.max_retries),
            retry_backoff_seconds=_read_float("ECOM_RETRY_BACKOFF_SECONDS", cls.retry_backoff_seconds),
            p95_sample_size=_read_int("ECOM_P95_SAMPLE_SIZE", cls.p95_sample_size),
            p95_rank=_read_int("ECOM_P95_RANK", cls.p95_rank),
            p95_max_ms=_read_float("ECOM_P95_MAX_MS", cls.p95_max_ms),
            max_error_rate=_read_float("ECOM_MAX_ERROR_RATE", cls.max_error_rate),
            min_correctness=_read_float("ECOM_MIN_CORRECTNESS", cls.min_correctness),
        )

    def p95(self, samples: Sequence[float]) -> float:
        """Return the configured 1-based rank (48th of 50) of ascending samples."""
        if not samples:
            raise ValueError("samples must not be empty")
        ordered = sorted(float(value) for value in samples)
        if len(ordered) < self.p95_sample_size:
            raise ValueError(
                f"need at least {self.p95_sample_size} samples, got {len(ordered)}"
            )
        return ordered[self.p95_rank - 1]
