"""运行参数载体：所有可调参数只从环境变量读取，默认值集中在本文件。

环境变量：
    DATABASE_URL            PostgreSQL 连接串（宿主机默认指向 compose 映射端口 55433）
    CLEARING_BATCH_SIZE     单次清分扫描的最大订单数（默认 200）
    TXN_LOCK_TIMEOUT_MS     单事务 lock_timeout（毫秒，默认 5000）
    TXN_MAX_RETRIES         死锁/序列化失败重试次数（默认 3）
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "postgresql://clearing:clearing@127.0.0.1:55433/clearing"
DEFAULT_CLEARING_BATCH_SIZE = 200
DEFAULT_TXN_LOCK_TIMEOUT_MS = 5000
DEFAULT_TXN_MAX_RETRIES = 3


@dataclass(frozen=True)
class Settings:
    database_url: str
    clearing_batch_size: int
    txn_lock_timeout_ms: int
    txn_max_retries: int


def load_settings() -> Settings:
    """从环境变量构造 Settings；非法值直接 fail-fast。"""
    settings = Settings(
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        clearing_batch_size=int(
            os.environ.get("CLEARING_BATCH_SIZE", str(DEFAULT_CLEARING_BATCH_SIZE))
        ),
        txn_lock_timeout_ms=int(
            os.environ.get("TXN_LOCK_TIMEOUT_MS", str(DEFAULT_TXN_LOCK_TIMEOUT_MS))
        ),
        txn_max_retries=int(
            os.environ.get("TXN_MAX_RETRIES", str(DEFAULT_TXN_MAX_RETRIES))
        ),
    )
    if not settings.database_url:
        raise ValueError("DATABASE_URL must not be empty")
    if settings.clearing_batch_size <= 0:
        raise ValueError("CLEARING_BATCH_SIZE must be positive")
    if settings.txn_lock_timeout_ms <= 0:
        raise ValueError("TXN_LOCK_TIMEOUT_MS must be positive")
    if settings.txn_max_retries <= 0:
        raise ValueError("TXN_MAX_RETRIES must be positive")
    return settings
