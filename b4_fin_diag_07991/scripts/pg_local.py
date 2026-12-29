"""本地一次性 PostgreSQL 集群管理（无 Docker 时的可复现路径）。

- 优先使用环境变量 B4_PG_DSN 指向的已有实例；
- 否则在 b4_fin_diag_07991/.pglocal/ 下 initdb 一个仅监听 127.0.0.1 的
  PostgreSQL 集群，端口、用户、库名全部来自 workspace/config.py 的环境变量。

用法：
    python scripts/pg_local.py ensure
    python scripts/pg_local.py status
    python scripts/pg_local.py stop
"""

from __future__ import annotations

import argparse
import glob
import json
import shutil
import subprocess
import sys
from pathlib import Path

B4_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_DIR = B4_ROOT / "workspace"
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

import config  # noqa: E402
import db as db_module  # noqa: E402

LOCAL_DIR = B4_ROOT / ".pglocal"
DATA_DIR = LOCAL_DIR / "data"
LOG_FILE = LOCAL_DIR / "postgres.log"


def find_pg_bin_dir(settings: config.Settings) -> Path:
    if settings.pg_bin_dir:
        return Path(settings.pg_bin_dir)
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    candidates = sorted(glob.glob("/usr/lib/postgresql/*/bin"))
    if not candidates:
        raise RuntimeError(
            "未找到 PostgreSQL 服务端二进制（initdb/pg_ctl）。请安装 PostgreSQL 14+，"
            "或设置 B4_PG_DSN 指向已有实例，或使用 docker compose up -d。"
        )
    return Path(candidates[-1])


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    return proc


def _is_running(bin_dir: Path) -> bool:
    if not (DATA_DIR / "postmaster.pid").exists():
        return False
    proc = subprocess.run(
        [str(bin_dir / "pg_ctl"), "-D", str(DATA_DIR), "status"],
        text=True,
        capture_output=True,
    )
    return proc.returncode == 0


def _can_connect(url: str) -> bool:
    try:
        conn = db_module.connect_url(url, autocommit=True)
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        conn.close()
        return True
    except Exception:  # noqa: BLE001
        return False


def _ensure_database(settings: config.Settings) -> None:
    maint = settings.maintenance_url()
    conn = db_module.connect_url(maint, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (settings.pg_db,))
            if cur.fetchone() is None:
                cur.execute(f'CREATE DATABASE "{settings.pg_db}"')
    finally:
        conn.close()


def ensure_cluster() -> config.Settings:
    """确保配置指向的 PostgreSQL 可连接；未设置 B4_PG_DSN 时自动拉起本地集群。"""
    settings = config.load_settings()
    if _can_connect(settings.maintenance_url()):
        _ensure_database(settings)
        return settings

    if settings.pg_dsn:
        raise RuntimeError(f"无法连接 B4_PG_DSN 指向的 PostgreSQL: {settings.pg_host}:{settings.pg_port}")

    bin_dir = find_pg_bin_dir(settings)
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    if not DATA_DIR.exists():
        _run(
            [
                str(bin_dir / "initdb"),
                "-D",
                str(DATA_DIR),
                "-U",
                settings.pg_user,
                "-A",
                "trust",
                "--encoding=UTF8",
                "--locale=C",
            ]
        )
    if not _is_running(bin_dir):
        socket_dir = LOCAL_DIR / "socket"
        socket_dir.mkdir(parents=True, exist_ok=True)
        _run(
            [
                str(bin_dir / "pg_ctl"),
                "-D",
                str(DATA_DIR),
                "-l",
                str(LOG_FILE),
                "-o",
                f"-p {settings.pg_port} -h {settings.pg_host} -k {socket_dir}",
                "start",
            ]
        )
    _ensure_database(settings)
    if not _can_connect(settings.maintenance_url()):
        raise RuntimeError("本地 PostgreSQL 启动后仍无法连接，请查看 .pglocal/postgres.log")
    return settings


def stop_cluster() -> None:
    settings = config.load_settings()
    if not DATA_DIR.exists():
        return
    bin_dir = find_pg_bin_dir(settings)
    if _is_running(bin_dir):
        _run([str(bin_dir / "pg_ctl"), "-D", str(DATA_DIR), "-m", "fast", "stop"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="ensure", choices=["ensure", "status", "stop"])
    args = parser.parse_args(argv)
    if args.action == "stop":
        stop_cluster()
        print(json.dumps({"stopped": True}))
        return 0
    settings = ensure_cluster()
    payload = {
        "host": settings.pg_host,
        "port": settings.pg_port,
        "user": settings.pg_user,
        "database": settings.pg_db,
        "ready": _can_connect(settings.maintenance_url()),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
