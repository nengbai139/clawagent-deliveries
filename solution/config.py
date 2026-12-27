"""管道参数配置载体。

所有可调参数统一由环境变量注入（`PIPELINE_*`），默认值只在本文件出现；
`solution/migrate_and_backfill.py` 不得写死连接串 / 端口 / 路径 / 批量大小等参数。
回滚值见 docs/orders/17387.md「参数与回滚」一节。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

REPO_ROOT = Path(__file__).resolve().parents[1]

BACKEND_VALUES = ("auto", "postgres", "mock")


class ConfigError(ValueError):
    """配置值非法。"""


def _resolve_path(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else REPO_ROOT / path


def _int_env(env: Mapping[str, str], name: str, default: str) -> int:
    raw = env.get(name, default)
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} 必须是整数，收到 {raw!r}") from exc


def _positive_int(env: Mapping[str, str], name: str, default: str) -> int:
    value = _int_env(env, name, default)
    if value <= 0:
        raise ConfigError(f"{name} 必须 > 0，收到 {value}")
    return value


@dataclass(frozen=True)
class PipelineSettings:
    backend: str
    dsn: str
    seed_path: Path
    migrations_dir: Path
    up_sql_path: Path
    down_sql_path: Path
    batch_size: int
    amount_scale: int
    amount_tolerance: str
    lock_timeout_ms: int
    period_start: str
    period_end: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "PipelineSettings":
        env = os.environ if environ is None else environ

        backend = str(env.get("PIPELINE_BACKEND", "auto")).strip().lower()
        if backend not in BACKEND_VALUES:
            raise ConfigError(f"PIPELINE_BACKEND 只能是 {BACKEND_VALUES}，收到 {backend!r}")
        dsn = str(env.get("PIPELINE_DSN", "")).strip()
        if backend == "auto":
            backend = "postgres" if dsn else "mock"
        if backend == "postgres" and not dsn:
            raise ConfigError("PIPELINE_BACKEND=postgres 时必须设置 PIPELINE_DSN")

        migrations_dir = _resolve_path(env.get("PIPELINE_MIGRATIONS_DIR", "db/migrations"))
        up_raw = env.get("PIPELINE_UP_SQL", "")
        down_raw = env.get("PIPELINE_DOWN_SQL", "")
        up_sql_path = _resolve_path(up_raw) if up_raw else migrations_dir / "001_up.sql"
        down_sql_path = _resolve_path(down_raw) if down_raw else migrations_dir / "001_down.sql"

        amount_scale = _int_env(env, "PIPELINE_AMOUNT_SCALE", "4")
        if amount_scale < 0 or amount_scale > 4:
            raise ConfigError(f"PIPELINE_AMOUNT_SCALE 必须在 0..4（列定义为 NUMERIC(20,4)），收到 {amount_scale}")

        return cls(
            backend=backend,
            dsn=dsn,
            seed_path=_resolve_path(env.get("PIPELINE_SEED_PATH", "fixtures/usage_events.json")),
            migrations_dir=migrations_dir,
            up_sql_path=up_sql_path,
            down_sql_path=down_sql_path,
            batch_size=_positive_int(env, "PIPELINE_BATCH_SIZE", "500"),
            amount_scale=amount_scale,
            amount_tolerance=str(env.get("PIPELINE_AMOUNT_TOLERANCE", "0.0001")),
            lock_timeout_ms=_positive_int(env, "PIPELINE_LOCK_TIMEOUT_MS", "5000"),
            period_start=str(env.get("PIPELINE_PERIOD_START", "2026-01-01T00:00:00+00:00")),
            period_end=str(env.get("PIPELINE_PERIOD_END", "2026-02-01T00:00:00+00:00")),
        )
