"""本地临时 PostgreSQL 集群管理（无 Docker 时的可复现路径）。

- 若设置了 EMR_PG_DSN，直接使用该连接串；
- 否则在 harbor/emr-b4-07948/.pglocal/ 下 initdb 一个仅监听 127.0.0.1 的
  一次性集群（默认端口 55432），复用同一个数据目录。
"""

from __future__ import annotations

import fcntl
import glob
import os
import shutil
import subprocess
import time
from pathlib import Path

import psycopg
from psycopg import conninfo

import config


def find_pg_bin_dir() -> Path:
    if config.PG_BIN_DIR:
        return Path(config.PG_BIN_DIR)
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    candidates = sorted(glob.glob("/usr/lib/postgresql/*/bin"))
    if not candidates:
        raise RuntimeError(
            "未找到 PostgreSQL 服务端二进制（initdb/pg_ctl）。"
            "请安装 PostgreSQL 14+，或设置 EMR_PG_DSN 指向已有实例，或使用 docker compose。"
        )
    return Path(candidates[-1])


def _base_conninfo(**overrides: object) -> str:
    params = {
        "host": config.PG_HOST,
        "port": config.PG_PORT,
        "user": config.PG_USER,
        "dbname": config.PG_DB,
    }
    params.update(overrides)
    return conninfo.make_conninfo(**params)


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )


def _is_running(bin_dir: Path, data_dir: Path) -> bool:
    if not (data_dir / "postmaster.pid").exists():
        return False
    proc = subprocess.run(
        [str(bin_dir / "pg_ctl"), "-D", str(data_dir), "status"],
        text=True,
        capture_output=True,
    )
    return proc.returncode == 0


def _ensure_database() -> None:
    dsn = conninfo.make_conninfo(
        host=config.PG_HOST,
        port=config.PG_PORT,
        user=config.PG_USER,
        dbname="postgres",
    )
    with psycopg.connect(dsn, autocommit=True) as conn:
        row = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (config.PG_DB,)
        ).fetchone()
        if row is None:
            conn.execute(
                psycopg.sql.SQL("CREATE DATABASE {}").format(
                    psycopg.sql.Identifier(config.PG_DB)
                )
            )


def ensure_cluster() -> str:
    """确保本地集群与目标库存在并返回 DSN。"""
    root = config.PG_DATA_DIR
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / ".lock"
    with open(lock_path, "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        bin_dir = find_pg_bin_dir()
        data_dir = root / "data"
        socket_dir = root / "socket"
        log_path = root / "postgres.log"
        socket_dir.mkdir(parents=True, exist_ok=True)

        if not (data_dir / "PG_VERSION").exists():
            _run(
                [
                    str(bin_dir / "initdb"),
                    "-D",
                    str(data_dir),
                    "-U",
                    config.PG_USER,
                    "--auth=trust",
                    "--encoding=UTF8",
                    "--locale=C",
                ]
            )
        if not _is_running(bin_dir, data_dir):
            options = (
                f"-p {config.PG_PORT} -k {socket_dir} "
                f"-c listen_addresses={config.PG_HOST}"
            )
            _run(
                [
                    str(bin_dir / "pg_ctl"),
                    "-D",
                    str(data_dir),
                    "-l",
                    str(log_path),
                    "-o",
                    options,
                    "-w",
                    "start",
                ]
            )
        _ensure_database()
    return _base_conninfo()


def wait_until_running(timeout: float = 15.0) -> None:
    dsn = _base_conninfo(dbname="postgres")
    deadline = time.time() + timeout
    last: Exception | None = None
    while time.time() < deadline:
        try:
            with psycopg.connect(dsn, connect_timeout=1) as conn:
                conn.execute("SELECT 1")
            return
        except Exception as exc:  # pragma: no cover - 启动竞态
            last = exc
            time.sleep(0.2)
    raise RuntimeError(f"local PostgreSQL not ready: {last}")
