"""实验台配置读取（订单 #2982）。

⚠️ **口径（验收标准 5.3：配置以环境变量/配置文件提交，不硬编码）**：
- 连接池参数、worker 数、请求比例**只从 env 文件 / 环境变量读**；
- **缺一个键就报错**（不静默默认回退）；
- **env 文件与进程环境变量冲突（同键不同值）就报错**⇒ 避免「跑的是哪一套参数」
  说不清；
- **env 文件里出现未知键就报错**⇒ 变量名拼错要当场暴露，而不是被忽略。

⇒ 于是「每个候选值只有一个受控来源」：`config/baseline.env` 与
`config/tuned.env`。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.core.config import (
    ENV_DB_MAX_OVERFLOW,
    ENV_DB_POOL_PRE_PING,
    ENV_DB_POOL_RECYCLE_SECONDS,
    ENV_DB_POOL_SIZE,
    ENV_DB_POOL_TIMEOUT_SECONDS,
    ENV_DATABASE_URL,
    DbPoolSettings,
)

ENV_API_WORKERS = "API_WORKERS"
ENV_BENCH_READ_RATIO = "BENCH_READ_RATIO"
ENV_BENCH_HOST = "BENCH_HOST"
ENV_BENCH_PORT = "BENCH_PORT"
ENV_BENCH_SEED = "BENCH_SEED"
ENV_BENCH_TENANTS = "BENCH_TENANTS"
ENV_BENCH_RECORDS_PER_TENANT = "BENCH_RECORDS_PER_TENANT"
ENV_BENCH_DB_WORK_MS = "BENCH_DB_WORK_MS"

REQUIRED_KEYS = (
    ENV_DATABASE_URL,
    ENV_DB_POOL_SIZE,
    ENV_DB_MAX_OVERFLOW,
    ENV_DB_POOL_TIMEOUT_SECONDS,
    ENV_DB_POOL_RECYCLE_SECONDS,
    ENV_DB_POOL_PRE_PING,
    ENV_API_WORKERS,
    ENV_BENCH_READ_RATIO,
    ENV_BENCH_HOST,
    ENV_BENCH_PORT,
    ENV_BENCH_SEED,
    ENV_BENCH_TENANTS,
    ENV_BENCH_RECORDS_PER_TENANT,
    ENV_BENCH_DB_WORK_MS,
)


class ConfigError(RuntimeError):
    """配置不合法（缺键、非法值、冲突、未知键）⇒ 该轮直接终止。"""


def parse_env_file(path: str | Path) -> dict[str, str]:
    """解析 `KEY=VALUE` 格式的 env 文件（`#` 开头为注释）。"""
    file_path = Path(path)
    if not file_path.is_file():
        raise ConfigError(f"配置文件不存在：{file_path}")
    values: dict[str, str] = {}
    for lineno, raw_line in enumerate(
        file_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ConfigError(f"{file_path}:{lineno} 不是 KEY=VALUE 格式：{raw_line!r}")
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if not key:
            raise ConfigError(f"{file_path}:{lineno} 变量名为空")
        if key in values:
            raise ConfigError(f"{file_path}:{lineno} 变量 {key} 重复定义")
        values[key] = value
    return values


def merge_env(
    env_file_values: Mapping[str, str], environ: Mapping[str, str]
) -> dict[str, str]:
    """把 env 文件与进程环境变量合并。

    - 同键同值 ⇒ 正常（跑脚本时往往就是「文件值 → 进程环境」）；
    - 同键不同值 ⇒ **报错**（口径要求：冲突就终止该轮）；
    - 只在文件里 ⇒ 取文件值；只在环境里 ⇒ 取环境值。
    """
    merged: dict[str, str] = {}
    conflicts: list[str] = []
    for key, file_value in env_file_values.items():
        env_value = environ.get(key)
        if env_value is None:
            merged[key] = file_value
            continue
        if env_value.strip() != file_value.strip():
            conflicts.append(f"{key}: 文件={file_value!r} 环境变量={env_value!r}")
            continue
        merged[key] = file_value
    if conflicts:
        raise ConfigError(
            "env 文件与进程环境变量冲突 ⇒ 终止本轮：\n  " + "\n  ".join(conflicts)
        )
    for key, env_value in environ.items():
        merged.setdefault(key, env_value)
    unknown = sorted(set(env_file_values) - set(REQUIRED_KEYS))
    if unknown:
        raise ConfigError(f"env 文件里出现未知变量（拼错了？）：{unknown}")
    missing = [key for key in REQUIRED_KEYS if key not in merged]
    if missing:
        raise ConfigError(f"缺少必需的环境变量 ⇒ 拒绝启动：{missing}")
    return merged


def _as_int(values: Mapping[str, str], key: str) -> int:
    raw = values.get(key, "")
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"环境变量 {key} 必须是整数，当前值 {raw!r}") from exc


def _as_float(values: Mapping[str, str], key: str) -> float:
    raw = values.get(key, "")
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"环境变量 {key} 必须是数字，当前值 {raw!r}") from exc


def _as_bool(values: Mapping[str, str], key: str) -> bool:
    raw = values.get(key, "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"环境变量 {key} 必须是布尔值，当前值 {raw!r}")


@dataclass(frozen=True)
class LabSettings:
    """实验台的有效配置（一轮压测就以它为准）。"""

    database_url: str
    pool: DbPoolSettings
    api_workers: int
    read_ratio: float
    host: str
    port: int
    seed: int
    tenants: int
    records_per_tenant: int
    db_work_ms: int

    @property
    def max_connections_total(self) -> int:
        """全部 worker 最多同时占用的数据库连接数（= 每 worker 上限 × worker 数）。"""
        return self.pool.max_connections_per_worker * self.api_workers

    def public_dict(self) -> dict[str, object]:
        """对外暴露的配置（**不含口令**）⇒ 供 /api/lab/config 与 --show-config。"""
        return {
            "database_url": redact_url(self.database_url),
            "pool_size": self.pool.pool_size,
            "max_overflow": self.pool.max_overflow,
            "pool_timeout_seconds": self.pool.pool_timeout_seconds,
            "pool_recycle_seconds": self.pool.pool_recycle_seconds,
            "pool_pre_ping": self.pool.pre_ping,
            "max_connections_per_worker": self.pool.max_connections_per_worker,
            "api_workers": self.api_workers,
            "max_connections_total": self.max_connections_total,
            "read_ratio": self.read_ratio,
            "host": self.host,
            "port": self.port,
            "seed": self.seed,
            "tenants": self.tenants,
            "records_per_tenant": self.records_per_tenant,
            "db_work_ms": self.db_work_ms,
        }


def redact_url(url: str) -> str:
    """把 URL 里的口令抹掉（**交付物里不出现凭据**）。"""
    if "@" not in url:
        return url
    scheme, _, rest = url.partition("://")
    _, _, host = rest.rpartition("@")
    return f"{scheme}://***@{host}"


def load_settings(
    env_file: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> LabSettings:
    """从 env 文件（可选）+ 进程环境变量装配有效配置。"""
    environ = os.environ if environ is None else environ
    file_values = parse_env_file(env_file) if env_file else {}
    values = merge_env(file_values, environ)

    pool = DbPoolSettings(
        pool_size=_as_int(values, ENV_DB_POOL_SIZE),
        max_overflow=_as_int(values, ENV_DB_MAX_OVERFLOW),
        pool_timeout_seconds=_as_int(values, ENV_DB_POOL_TIMEOUT_SECONDS),
        pool_recycle_seconds=_as_int(values, ENV_DB_POOL_RECYCLE_SECONDS),
        pre_ping=_as_bool(values, ENV_DB_POOL_PRE_PING),
    )
    read_ratio = _as_float(values, ENV_BENCH_READ_RATIO)
    if not 0.0 <= read_ratio <= 1.0:
        raise ConfigError(f"{ENV_BENCH_READ_RATIO} 必须落在 [0,1]，当前值 {read_ratio}")
    workers = _as_int(values, ENV_API_WORKERS)
    if workers < 1:
        raise ConfigError(f"{ENV_API_WORKERS} 必须 >= 1，当前值 {workers}")

    return LabSettings(
        database_url=values[ENV_DATABASE_URL],
        pool=pool,
        api_workers=workers,
        read_ratio=read_ratio,
        host=values[ENV_BENCH_HOST],
        port=_as_int(values, ENV_BENCH_PORT),
        seed=_as_int(values, ENV_BENCH_SEED),
        tenants=_as_int(values, ENV_BENCH_TENANTS),
        records_per_tenant=_as_int(values, ENV_BENCH_RECORDS_PER_TENANT),
        db_work_ms=_as_int(values, ENV_BENCH_DB_WORK_MS),
    )
