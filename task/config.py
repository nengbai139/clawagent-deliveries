"""任务运行配置（唯一参数载体）。

所有可调参数都通过环境变量注入，默认值只在本模块出现一次；业务代码与测试
不得硬编码这些值（见 scripts/check_config_ast.py 的 AST 扫描）。

回滚方式：删除对应环境变量（或显式设置回 DEFAULTS 中的值）并重启进程即可；
无需改代码、无需重建镜像。
"""

from __future__ import annotations

import os
from dataclasses import dataclass


# 环境变量名 -> 默认值。默认值即回滚值。
DEFAULTS: dict[str, str] = {
    "EMR_DATABASE_URL": "sqlite+pysqlite:///./emr_local.db",
    "EMR_HOST": "127.0.0.1",
    "EMR_PORT": "8000",
    "EMR_CACHE_TTL_SECONDS": "30",
    "EMR_CACHE_MAX_ENTRIES": "1024",
    "EMR_BATCH_CHUNK_SIZE": "500",
    "EMR_RECENT_OBS_LIMIT": "10",
    "EMR_PERF_ROUNDS": "11",
    "EMR_PERF_WARMUP_ROUNDS": "2",
    "EMR_PERF_P95_BUDGET_MS": "250",
    "EMR_PERF_ERROR_BUDGET": "0",
    "EMR_PERF_PATIENTS_PER_ROUND": "20",
    "EMR_PERF_BATCH_SIZE": "120",
}


@dataclass(frozen=True)
class Settings:
    database_url: str
    host: str
    port: int
    cache_ttl_seconds: float
    cache_max_entries: int
    batch_chunk_size: int
    recent_obs_limit: int
    perf_rounds: int
    perf_warmup_rounds: int
    perf_p95_budget_ms: float
    perf_error_budget: float
    perf_patients_per_round: int
    perf_batch_size: int


def _env(name: str) -> str:
    return os.getenv(name, DEFAULTS[name])


def load_settings() -> Settings:
    """每次调用都重新读取环境变量（便于测试与热更新配置后的回滚验证）。"""
    return Settings(
        database_url=_env("EMR_DATABASE_URL"),
        host=_env("EMR_HOST"),
        port=int(_env("EMR_PORT")),
        cache_ttl_seconds=float(_env("EMR_CACHE_TTL_SECONDS")),
        cache_max_entries=int(_env("EMR_CACHE_MAX_ENTRIES")),
        batch_chunk_size=int(_env("EMR_BATCH_CHUNK_SIZE")),
        recent_obs_limit=int(_env("EMR_RECENT_OBS_LIMIT")),
        perf_rounds=int(_env("EMR_PERF_ROUNDS")),
        perf_warmup_rounds=int(_env("EMR_PERF_WARMUP_ROUNDS")),
        perf_p95_budget_ms=float(_env("EMR_PERF_P95_BUDGET_MS")),
        perf_error_budget=float(_env("EMR_PERF_ERROR_BUDGET")),
        perf_patients_per_round=int(_env("EMR_PERF_PATIENTS_PER_ROUND")),
        perf_batch_size=int(_env("EMR_PERF_BATCH_SIZE")),
    )
