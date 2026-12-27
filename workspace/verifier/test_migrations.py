"""迁移与回滚：H2 始终运行；设置 B5_PG_ADMIN_URL 时额外在真实 PostgreSQL 空库/旧库上验证。"""
from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from urllib.parse import unquote, urlparse

import pytest

from harness import WorkspaceConfig


def _run_maven_test(config: WorkspaceConfig, test_name: str) -> subprocess.CompletedProcess:
    cmd = [*config.maven, "-q", f"-Dtest={test_name}", "test"]
    if config.maven_repo:
        cmd.append(f"-Dmaven.repo.local={config.maven_repo}")
    return subprocess.run(
        cmd,
        cwd=config.workspace / "backend",
        capture_output=True,
        text=True,
        timeout=600,
    )


def test_h2_flyway_migrations_empty_legacy_and_rollback():
    """空库迁移到 v2 → 回滚 → 重新迁移；旧库停在 v1 → 升级到 v2 → 回滚。"""
    config = WorkspaceConfig.from_env()
    result = _run_maven_test(config, "MigrationRollbackTest")
    assert result.returncode == 0, f"{result.stdout[-3000:]}\n{result.stderr[-3000:]}"
    report_dir = config.workspace / "backend" / "target" / "surefire-reports"
    report = report_dir / "com.b5.renewal.MigrationRollbackTest.txt"
    assert report.exists(), f"missing surefire report: {report}"
    text = report.read_text(encoding="utf-8")
    assert "Tests run: 2, Failures: 0, Errors: 0" in text, text


def _parse_pg_admin_url():
    url = os.environ.get("B5_PG_ADMIN_URL")
    if not url:
        pytest.skip("set B5_PG_ADMIN_URL=postgresql://user@host:port/postgres to run PostgreSQL migration test")
    parsed = urlparse(url)
    if not parsed.hostname or not parsed.port:
        pytest.fail("B5_PG_ADMIN_URL must include host and port, e.g. postgresql://user@host:port/postgres")
    return {
        "url": url,
        "host": parsed.hostname,
        "port": str(parsed.port),
        "user": unquote(parsed.username or "postgres"),
        "password": unquote(parsed.password or ""),
        "database": parsed.path.lstrip("/") or "postgres",
    }


def _pg_env(pg: dict) -> dict:
    env = os.environ.copy()
    if pg["password"]:
        env["PGPASSWORD"] = pg["password"]
    return env


def _psql(pg: dict, database: str, args: list[str], stdin_text: str | None = None) -> str:
    psql = shutil.which("psql")
    assert psql, "psql not found"
    cmd = [psql, "-h", pg["host"], "-p", pg["port"], "-U", pg["user"], "-d", database, "-v", "ON_ERROR_STOP=1", "-At", *args]
    result = subprocess.run(
        cmd,
        input=stdin_text,
        capture_output=True,
        text=True,
        env=_pg_env(pg),
        timeout=120,
    )
    assert result.returncode == 0, f"psql failed: {result.stderr}\n{result.stdout}"
    return result.stdout.strip()


def _psql_file(pg: dict, database: str, path) -> None:
    _psql(pg, database, ["-f", str(path)])


def test_postgres_migrations_empty_legacy_and_rollback():
    """真实 PostgreSQL：空库应用 v1+v2，旧库从 v1 升 v2，再按 down 脚本回滚到空库。"""
    pg = _parse_pg_admin_url()
    createdb = shutil.which("createdb")
    dropdb = shutil.which("dropdb")
    assert createdb and dropdb, "createdb/dropdb not found"
    db_name = "b5_mig_" + uuid.uuid4().hex[:10]
    subprocess.run(
        [createdb, "-h", pg["host"], "-p", pg["port"], "-U", pg["user"], db_name],
        check=True,
        capture_output=True,
        text=True,
        env=_pg_env(pg),
        timeout=60,
    )
    try:
        backend = WorkspaceConfig.from_env().workspace / "backend"
        v1 = backend / "src" / "main" / "resources" / "db" / "migration" / "V1__init.sql"
        v2 = backend / "src" / "main" / "resources" / "db" / "migration" / "V2__seed.sql"
        down_v2 = backend / "src" / "main" / "resources" / "db" / "rollback" / "V2__seed__down.sql"
        down_v1 = backend / "src" / "main" / "resources" / "db" / "rollback" / "V1__init__down.sql"

        # 旧库场景：库中已有 v1 结构、尚未灌 v2 种子
        _psql_file(pg, db_name, v1)
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM members"]) == "0"
        _psql_file(pg, db_name, v2)
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM members"]) == "3"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_orders"]) == "2"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_records"]) == "1"

        # 回滚 v2 种子
        _psql_file(pg, db_name, down_v2)
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM members"]) == "0"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_orders"]) == "0"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_records"]) == "0"

        # 回滚 v1 结构
        _psql_file(pg, db_name, down_v1)
        remaining = _psql(
            pg,
            db_name,
            ["-c", "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('members','renewal_orders','renewal_records','flyway_schema_history')"],
        )
        assert remaining == "0", remaining

        # 空库重新应用 v1 + v2
        _psql_file(pg, db_name, v1)
        _psql_file(pg, db_name, v2)
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM members"]) == "3"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_orders"]) == "2"
        assert _psql(pg, db_name, ["-c", "SELECT COUNT(*) FROM renewal_records"]) == "1"
    finally:
        subprocess.run(
            [dropdb, "-h", pg["host"], "-p", pg["port"], "-U", pg["user"], "--if-exists", db_name],
            capture_output=True,
            text=True,
            env=_pg_env(pg),
            timeout=60,
        )
