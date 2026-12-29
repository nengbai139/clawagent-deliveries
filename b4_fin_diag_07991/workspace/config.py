"""配置唯一来源（财务中台故障诊断任务 / 订单 17004）。

所有默认值只在本文件出现；其余模块（workspace/db.py、workspace/ledger_service.py、
verifier/run.py、scripts/*.py、tests/*）都通过 :func:`load_settings` 读取。
环境变量在进程启动时读取（下次进程启动生效）；取消环境变量即回滚到下列默认值：

    B4_PG_HOST=127.0.0.1          # 回滚值 127.0.0.1
    B4_PG_PORT=55442              # 回滚值 55442（docker-compose 映射到容器 5432）
    B4_PG_USER=finance            # 回滚值 finance
    B4_PG_PASSWORD=finance_local  # 回滚值 finance_local（仅本地虚构口令）
    B4_PG_DB=finance_diag         # 回滚值 finance_diag
    B4_PG_DSN=                    # 非空时覆盖上面五项
    B4_PG_BIN_DIR=                # 空则自动发现 initdb/pg_ctl
    B4_SLOW_P95_MS=50             # 慢查询 P95 阈值（毫秒）
    B4_SLOW_QUERY_LIMIT=2000      # 慢查询返回条数
    B4_SLOW_QUERY_ROUNDS=10       # 慢查询计时轮数
    B4_LOCK_TIMEOUT_MS=300        # 行锁等待超时（毫秒）
    B4_LOCK_THREADS=20            # 行锁并发线程数
    B4_LOCK_ROUNDS=10             # 每线程转账轮数
    B4_MUTATION_MIN_KILL=80       # 变异杀灭率下限（百分比）
    B4_TRIAL_MODEL=deepseek-flash # 试做模型标识
    B4_TRIAL_MAX_TOKENS=16384      # 试做单次最大输出 token
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


def _get(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name)
    if value is None or value == "":
        return default
    return value


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    return int(_get(env, name, str(default)))


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    return float(_get(env, name, str(default)))


@dataclass(frozen=True)
class Settings:
    pg_host: str
    pg_port: int
    pg_user: str
    pg_password: str
    pg_db: str
    pg_dsn: str
    pg_bin_dir: str
    slow_p95_ms: float
    slow_query_limit: int
    slow_query_rounds: int
    lock_timeout_ms: int
    lock_threads: int
    lock_rounds: int
    mutation_min_kill: float
    trial_model: str
    trial_max_tokens: int

    @property
    def database_url(self) -> str:
        if self.pg_dsn:
            return self.pg_dsn
        return (
            f"postgresql://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_db}"
        )

    def maintenance_url(self) -> str:
        if self.pg_dsn:
            # 替换库名部分为 postgres，用于 CREATE/DROP DATABASE
            base, _, _ = self.pg_dsn.rpartition("/")
            return f"{base}/postgres"
        return (
            f"postgresql://{self.pg_user}:{self.pg_password}"
            f"@{self.pg_host}:{self.pg_port}/postgres"
        )


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    return Settings(
        pg_host=_get(source, "B4_PG_HOST", "127.0.0.1"),
        pg_port=_int(source, "B4_PG_PORT", 55442),
        pg_user=_get(source, "B4_PG_USER", "finance"),
        pg_password=_get(source, "B4_PG_PASSWORD", "finance_local"),
        pg_db=_get(source, "B4_PG_DB", "finance_diag"),
        pg_dsn=_get(source, "B4_PG_DSN", ""),
        pg_bin_dir=_get(source, "B4_PG_BIN_DIR", ""),
        slow_p95_ms=_float(source, "B4_SLOW_P95_MS", 50.0),
        slow_query_limit=_int(source, "B4_SLOW_QUERY_LIMIT", 2000),
        slow_query_rounds=_int(source, "B4_SLOW_QUERY_ROUNDS", 10),
        lock_timeout_ms=_int(source, "B4_LOCK_TIMEOUT_MS", 300),
        lock_threads=_int(source, "B4_LOCK_THREADS", 20),
        lock_rounds=_int(source, "B4_LOCK_ROUNDS", 10),
        mutation_min_kill=_float(source, "B4_MUTATION_MIN_KILL", 80.0),
        trial_model=_get(source, "B4_TRIAL_MODEL", "deepseek-flash"),
        trial_max_tokens=_int(source, "B4_TRIAL_MAX_TOKENS", 16384),
    )
