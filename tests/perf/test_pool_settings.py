"""连接池配置的测试（订单 #2982 · 验收标准 5.3：配置以 env/配置文件提交，不硬编码）。

覆盖的口径：

- **候选值只有一个受控来源**：两套 env 文件只允许在「被调的参数」上不同；
- **缺键 / 未知键 / 与进程环境冲突 / 非法值 ⇒ 一律报错**（不静默默认回退）；
- **平台应用**（`app/`）也从环境变量取连接池参数，PostgreSQL 下**缺参数拒绝建引擎**。

⚠️ 测试里刻意用「不是候选值」的数字（如 7/3/11/13）⇒
   一旦代码里写死了候选值，这些断言就会失败。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from app.core.config import (
    ENV_DB_MAX_OVERFLOW,
    ENV_DB_POOL_RECYCLE_SECONDS,
    ENV_DB_POOL_SIZE,
    ENV_DB_POOL_TIMEOUT_SECONDS,
    DbPoolSettings,
    Settings,
)
from app.core.db import build_engine
from bench_app.settings import ConfigError, load_settings, parse_env_file
from tests.support import postgres

ROOT = Path(__file__).resolve().parents[2]
BASELINE_ENV = ROOT / "config" / "baseline.env"
TUNED_ENV = ROOT / "config" / "tuned.env"

# 两套 env 之间**允许不同**的键（= 本单实际被调的参数）
ALLOWED_DIFF_KEYS = {ENV_DB_POOL_SIZE, ENV_DB_MAX_OVERFLOW}


def _write_env(tmp_path: Path, overrides: dict[str, str], drop: tuple[str, ...] = ()) -> Path:
    """复制一份 tuned.env，按 overrides 改写 / 按 drop 删键 ⇒ 造测试用的 env 文件。"""
    values = parse_env_file(TUNED_ENV)
    for key, value in overrides.items():
        values[key] = value
    for key in drop:
        values.pop(key, None)
    path = tmp_path / "case.env"
    path.write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()) + "\n",
        encoding="utf-8",
    )
    return path


# --------------------------------------------------------------------------
# 两套 env 的差异面（参数矩阵的「隔离变量」有测试保障）
# --------------------------------------------------------------------------
def test_env文件_键集合完全一致() -> None:
    baseline = parse_env_file(BASELINE_ENV)
    tuned = parse_env_file(TUNED_ENV)
    assert set(baseline) == set(tuned), (
        f"两套 env 的变量集合不一致："
        f"只在 baseline 里的={sorted(set(baseline) - set(tuned))}，"
        f"只在 tuned 里的={sorted(set(tuned) - set(baseline))}"
    )


def test_env文件_只差连接池大小与溢出数() -> None:
    """**除被调的参数外，其余必须完全一致** ⇒ 前后对比才是「单变量」对比。"""
    baseline = parse_env_file(BASELINE_ENV)
    tuned = parse_env_file(TUNED_ENV)
    differing = {key for key in baseline if baseline[key] != tuned[key]}
    assert differing == ALLOWED_DIFF_KEYS, (
        f"两套 env 只允许在 {sorted(ALLOWED_DIFF_KEYS)} 上不同，"
        f"实际差异键={sorted(differing)}"
    )
    # 超时与回收周期是「不变项」（隔离变量）⇒ 两轮必须一模一样
    for key in (ENV_DB_POOL_TIMEOUT_SECONDS, ENV_DB_POOL_RECYCLE_SECONDS):
        assert baseline[key] == tuned[key]


def test_env文件_不含口令() -> None:
    """交付物里不出现凭据：DSN 必须是「无口令」形式。"""
    for path in (BASELINE_ENV, TUNED_ENV):
        url = parse_env_file(path)["APP_DATABASE_URL"]
        assert "@" in url, "DSN 至少要带主机部分"
        userinfo = url.split("://", 1)[1].split("@", 1)[0]
        assert ":" not in userinfo, f"{path.name} 的 DSN 里出现了口令"


# --------------------------------------------------------------------------
# 实验台配置的 fail-closed 行为
# --------------------------------------------------------------------------
def test_缺变量报错(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, {}, drop=(ENV_DB_POOL_SIZE,))
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file, environ={})
    assert "缺少必需的环境变量" in str(excinfo.value)


def test_未知变量报错(tmp_path: Path) -> None:
    """变量名拼错要当场暴露（而不是被忽略）。"""
    env_file = _write_env(tmp_path, {"DB_POOL_SIZ": "5"})
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file, environ={})
    assert "未知变量" in str(excinfo.value)


def test_文件与进程环境冲突报错(tmp_path: Path) -> None:
    """env 文件与进程环境变量同键不同值 ⇒ 终止（不然说不清跑的是哪一套参数）。"""
    env_file = _write_env(tmp_path, {})
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file, environ={ENV_DB_POOL_SIZE: "999"})
    assert "冲突" in str(excinfo.value)


def test_非法值报错(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, {ENV_DB_POOL_SIZE: "abc"})
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file, environ={})
    assert "必须是整数" in str(excinfo.value)


def test_非法布尔值报错(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, {"DB_POOL_PRE_PING": "maybe"})
    with pytest.raises(ConfigError) as excinfo:
        load_settings(env_file, environ={})
    assert "必须是布尔值" in str(excinfo.value)


def test_读到的池参数与环境变量一致(tmp_path: Path) -> None:
    """有效配置来自 env 文件 ⇒ 文件改了就变，代码里改不动。"""
    env_file = _write_env(
        tmp_path,
        {
            ENV_DB_POOL_SIZE: "7",
            ENV_DB_MAX_OVERFLOW: "3",
            ENV_DB_POOL_TIMEOUT_SECONDS: "11",
            ENV_DB_POOL_RECYCLE_SECONDS: "13",
        },
    )
    settings = load_settings(env_file, environ={})
    assert settings.pool.pool_size == 7
    assert settings.pool.max_overflow == 3
    assert settings.pool.pool_timeout_seconds == 11
    assert settings.pool.pool_recycle_seconds == 13
    assert settings.max_connections_total == (7 + 3) * settings.api_workers


def test_公开配置里不含口令(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, {})
    settings = load_settings(env_file, environ={})
    assert "***" in settings.public_dict()["database_url"]


# --------------------------------------------------------------------------
# 平台应用（app/）也从环境变量取池参数
# --------------------------------------------------------------------------
def test_平台应用_未配置池参数时为None() -> None:
    settings = Settings.from_env({})
    assert settings.db_pool_settings is None


def test_平台应用_只配一半报错() -> None:
    """连接池参数只配一半最容易出事故 ⇒ 拒绝启动。"""
    settings = Settings.from_env({ENV_DB_POOL_SIZE: "7"})
    with pytest.raises(ValueError) as excinfo:
        settings.db_pool_settings
    assert ENV_DB_MAX_OVERFLOW in str(excinfo.value)


def test_平台应用_非法值报错() -> None:
    with pytest.raises(ValueError):
        Settings.from_env(
            {
                ENV_DB_POOL_SIZE: "abc",
                ENV_DB_MAX_OVERFLOW: "3",
                ENV_DB_POOL_TIMEOUT_SECONDS: "30",
                ENV_DB_POOL_RECYCLE_SECONDS: "1800",
            }
        )


def test_平台应用_从环境变量取池参数() -> None:
    settings = Settings.from_env(
        {
            ENV_DB_POOL_SIZE: "7",
            ENV_DB_MAX_OVERFLOW: "3",
            ENV_DB_POOL_TIMEOUT_SECONDS: "11",
            ENV_DB_POOL_RECYCLE_SECONDS: "13",
        }
    )
    pool = settings.db_pool_settings
    assert pool is not None
    assert (pool.pool_size, pool.max_overflow) == (7, 3)
    assert (pool.pool_timeout_seconds, pool.pool_recycle_seconds) == (11, 13)
    assert pool.max_connections_per_worker == 10


def test_PostgreSQL缺池参数拒绝建引擎() -> None:
    """fail-closed：PostgreSQL 下没给池参数 ⇒ 不许悄悄用代码里的默认池。"""
    with pytest.raises(ValueError) as excinfo:
        build_engine("postgresql+psycopg://user@127.0.0.1:5432/db")
    assert "连接池参数" in str(excinfo.value)


def test_没有连接串拒绝建引擎() -> None:
    """**没配连接串 ⇒ 拒绝建引擎**（不静默连到别的库、不退回别的数据库）。"""
    with pytest.raises(ValueError) as excinfo:
        build_engine("")
    assert "APP_DATABASE_URL" in str(excinfo.value)


def test_真PostgreSQL上建出的引擎带上了池参数() -> None:
    """**在真 PostgreSQL 16 上**验证池参数确实生效（不是只在内存库里自说自话）。

    ⚠️ 连接串**只从环境变量读** ⇒ 没有 PostgreSQL 就 **skip**（不退化成别的库）。
    """
    url = postgres.require_pg_url()
    pool = DbPoolSettings(
        pool_size=7,
        max_overflow=3,
        pool_timeout_seconds=11,
        pool_recycle_seconds=13,
    )
    engine = build_engine(url, pool_settings=pool)
    try:
        assert engine.pool.size() == 7
        assert engine.pool._max_overflow == 3
        assert engine.pool._timeout == 11
        assert engine.pool._recycle == 13
        with engine.connect() as connection:
            version = connection.execute(text("select version()")).scalar_one()
        assert "PostgreSQL 16" in version, f"后端不是 PostgreSQL 16：{version}"
    finally:
        engine.dispose()


def test_引擎的池参数来自配置() -> None:
    settings = Settings.from_env(
        {
            ENV_DB_POOL_SIZE: "7",
            ENV_DB_MAX_OVERFLOW: "3",
            ENV_DB_POOL_TIMEOUT_SECONDS: "11",
            ENV_DB_POOL_RECYCLE_SECONDS: "13",
        }
    )
    pool = settings.db_pool_settings
    assert pool is not None
    engine = build_engine("postgresql+psycopg://user@127.0.0.1:5432/db", pool_settings=pool)
    assert engine.pool.size() == 7
    assert engine.pool._max_overflow == 3
    assert engine.pool._timeout == 11
    assert engine.pool._recycle == 13
