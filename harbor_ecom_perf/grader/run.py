#!/usr/bin/env python3
"""Grader entry point for the Harbor ecom-perf task.

Usage:
  python -m grader.run --target reference_solution   # expected exit 0
  python -m grader.run --target empty                # expected exit 1
  python -m grader.run --target path/to/overlay      # custom/model attempt

The grader copies harbor_ecom_perf/workspace into a scratch directory, applies
the target overlay (if any), recreates the schema from the target's
migration/up.sql + seed.sql, launches uvicorn on 127.0.0.1:$HARBOR_APP_PORT
(default 8000), runs correctness_check then capacity_check, and prints a JSON
report. It never imports target code into the grader process.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional

import psycopg2
from sqlalchemy.engine import make_url

from . import config
from .checks.capacity_check import Thresholds, run_capacity
from .checks.correctness_check import run_correctness


def _platform_info() -> Dict[str, str]:
    versions = {"python": sys.version.split()[0], "platform": platform.platform()}
    for package in ("fastapi", "uvicorn", "sqlalchemy", "redis", "psycopg2-binary", "locust", "pytest"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not-installed"
    return versions


def _psycopg2_params(database_url: str) -> Dict[str, Any]:
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise ValueError(f"only PostgreSQL URLs are supported, got {url.drivername!r}")
    return {
        "host": url.host or "127.0.0.1",
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
        "dbname": url.database,
    }


def setup_database(database_url: str, runtime_dir: Path, log) -> None:
    migration_dir = runtime_dir / "migration"
    down_sql = (migration_dir / "down.sql").read_text(encoding="utf-8") if (migration_dir / "down.sql").exists() else ""
    up_sql = (migration_dir / "up.sql").read_text(encoding="utf-8")
    seed_sql = (migration_dir / "seed.sql").read_text(encoding="utf-8")
    conn = psycopg2.connect(**_psycopg2_params(database_url))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            if down_sql:
                cur.execute(down_sql)
                log(f"applied down.sql ({len(down_sql)} bytes)")
            cur.execute(up_sql)
            log(f"applied up.sql ({len(up_sql)} bytes)")
            cur.execute(seed_sql)
            log("applied seed.sql")
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema='public' ORDER BY table_name"
            )
            tables = [row[0] for row in cur.fetchall()]
            required = {"users", "products", "orders", "order_items"}
            missing = required - set(tables)
            if missing:
                raise RuntimeError(f"migration did not create tables: {sorted(missing)}")
    finally:
        conn.close()


def resolve_runtime_dir(root: Path, target: str, destination: Path) -> Path:
    workspace = root / "workspace"
    if not workspace.is_dir():
        raise RuntimeError(f"workspace directory missing: {workspace}")
    runtime_dir = destination / "app"
    shutil.copytree(workspace, runtime_dir)

    overlay: Optional[Path] = None
    if target == "empty":
        overlay = None
    elif target == "reference_solution":
        overlay = root / "reference_solution"
    else:
        candidate = Path(target).expanduser().resolve()
        if not candidate.is_dir():
            raise RuntimeError(
                f"unknown target {target!r}: expected 'empty', 'reference_solution', or a directory"
            )
        overlay = candidate

    if overlay is not None:
        if not overlay.is_dir():
            raise RuntimeError(f"overlay directory missing: {overlay}")
        copied = 0
        for source in overlay.rglob("*"):
            if source.is_dir():
                continue
            relative = source.relative_to(overlay)
            destination_file = runtime_dir / relative
            destination_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination_file)
            copied += 1
        if copied == 0:
            raise RuntimeError(f"overlay {overlay} contains no files")
    return runtime_dir


def _wait_for_health(base_url: str, process: subprocess.Popen, timeout: float = 30.0) -> None:
    import httpx

    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"app exited early with code {process.returncode}")
        try:
            response = httpx.get(f"{base_url}/health", timeout=2.0)
            if response.status_code == 200:
                return
            last_error = f"status={response.status_code}"
        except Exception as exc:  # connection refused while starting
            last_error = repr(exc)
        time.sleep(0.25)
    raise RuntimeError(f"app did not become healthy within {timeout}s: {last_error}")


def run_grader(
    target: str,
    report_path: Optional[str] = None,
    skip_capacity: bool = False,
    skip_correctness: bool = False,
) -> Dict[str, Any]:
    root = config.ROOT
    database_url = config.database_url()
    redis_url = config.redis_url()
    port = config.app_port()
    base_url = f"http://127.0.0.1:{port}"
    log_lines = []

    def log(message: str) -> None:
        line = f"[grader] {message}"
        log_lines.append(line)
        print(line, file=sys.stderr, flush=True)

    thresholds: Thresholds = config.thresholds_from_env()
    duration = config.duration_seconds()
    users = config.users()
    spawn_rate = config.spawn_rate()
    workers = config.app_workers()

    report: Dict[str, Any] = {
        "task": "harbor_ecom_perf",
        "target": target,
        "platform": _platform_info(),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }

    temp_dir = Path(tempfile.mkdtemp(prefix="harbor_ecom_perf_"))
    app_process: Optional[subprocess.Popen] = None
    exit_code = 2
    try:
        runtime_dir = resolve_runtime_dir(root, target, temp_dir)
        report["runtime_dir"] = str(runtime_dir)
        log(f"prepared runtime for target={target}")
        setup_database(database_url, runtime_dir, log)

        env = os.environ.copy()
        env["DATABASE_URL"] = database_url
        env["REDIS_URL"] = redis_url
        env["PYTHONPATH"] = str(runtime_dir)
        env.setdefault("APP_MAX_THREADS", "200")
        log_file = (temp_dir / "uvicorn.log").open("w", encoding="utf-8")
        app_process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "src.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                str(workers),
                "--log-level",
                "warning",
            ],
            cwd=str(runtime_dir),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        _wait_for_health(base_url, app_process)
        log(f"app healthy at {base_url}")

        if not skip_correctness:
            correctness = run_correctness(base_url, database_url, redis_url)
            report["correctness"] = correctness
            log(f"correctness passed={correctness['passed']}")
        else:
            report["correctness"] = {"skipped": True, "passed": True}

        if not skip_capacity:
            capacity = run_capacity(
                host=base_url,
                database_url=database_url,
                redis_url=redis_url,
                thresholds=thresholds,
                duration_seconds=duration,
                users=users,
                spawn_rate=spawn_rate,
            )
            report["capacity"] = capacity
            log(f"capacity passed={capacity['passed']}")
        else:
            report["capacity"] = {"skipped": True, "passed": True}

        passed = bool(report["correctness"]["passed"] and report["capacity"]["passed"])
        report["passed"] = passed
        exit_code = 0 if passed else 1
    except Exception as exc:
        report["passed"] = False
        report["error"] = repr(exc)
        log(f"harness error: {exc!r}")
        if app_process is not None and app_process.poll() is None:
            app_process.terminate()
        uvicorn_log = temp_dir / "uvicorn.log"
        if uvicorn_log.exists():
            report["uvicorn_log_tail"] = uvicorn_log.read_text(encoding="utf-8", errors="replace")[-4000:]
        exit_code = 2
    finally:
        if app_process is not None:
            # Terminate the whole process group so uvicorn workers never
            # outlive the grader and hold the listening port.
            try:
                os.killpg(os.getpgid(app_process.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                app_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(app_process.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
                app_process.wait(timeout=5)
        report["workers"] = config.app_workers()
        report["log"] = log_lines
        report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        report["exit_code"] = exit_code
        shutil.rmtree(temp_dir, ignore_errors=True)

    if report_path:
        path = Path(report_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Harbor ecom-perf grader")
    parser.add_argument("--target", required=True, help="empty | reference_solution | overlay dir")
    parser.add_argument("--report", default=None, help="optional JSON report path")
    parser.add_argument("--skip-capacity", action="store_true")
    parser.add_argument("--skip-correctness", action="store_true")
    args = parser.parse_args(argv)

    report = run_grader(
        target=args.target,
        report_path=args.report,
        skip_capacity=args.skip_capacity,
        skip_correctness=args.skip_correctness,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report.get("exit_code", 2))


if __name__ == "__main__":
    raise SystemExit(main())
