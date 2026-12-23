"""All verifier thresholds / ports / limits live here and are overridable via env.

No other verifier module hardcodes these numbers; `scripts/scan_hardcode.py`
AST-scans the verifier to prove it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class VerifierConfig:
    p95_ms: float
    p95_quantile: float
    max_error_rate: float
    rounds: int
    iterations: int
    workspace_port: int
    reference_port: int
    max_queries_per_list: int
    max_queries_per_detail: int
    frontend_max_requests: int
    frontend_min_bad_requests: int
    http_timeout_s: float


def load_config(overrides: dict | None = None) -> VerifierConfig:
    values = {
        "p95_ms": float(os.environ.get("VERIFY_P95_MS", "300")),
        "p95_quantile": float(os.environ.get("VERIFY_P95_QUANTILE", "0.95")),
        "max_error_rate": float(os.environ.get("VERIFY_ERROR_RATE", "0.001")),
        "rounds": int(os.environ.get("VERIFY_ROUNDS", "3")),
        "iterations": int(os.environ.get("VERIFY_ITERATIONS", "50")),
        "workspace_port": int(os.environ.get("VERIFY_WORKSPACE_PORT", "4173")),
        "reference_port": int(os.environ.get("VERIFY_REFERENCE_PORT", "4174")),
        "max_queries_per_list": int(os.environ.get("VERIFY_MAX_QUERIES_PER_LIST", "10")),
        "max_queries_per_detail": int(os.environ.get("VERIFY_MAX_QUERIES_PER_DETAIL", "4")),
        "frontend_max_requests": int(os.environ.get("VERIFY_FRONTEND_MAX_REQUESTS", "2")),
        "frontend_min_bad_requests": int(os.environ.get("VERIFY_FRONTEND_MIN_BAD_REQUESTS", "21")),
        "http_timeout_s": float(os.environ.get("VERIFY_HTTP_TIMEOUT_S", "30")),
    }
    if overrides:
        values.update({k: v for k, v in overrides.items() if v is not None})
    return VerifierConfig(**values)
