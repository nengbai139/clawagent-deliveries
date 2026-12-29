"""判分入口（订单 17004 · 财务中台故障诊断与恢复）。

两个基线：
  --baseline-empty      直接把 workspace/ 当作提交（空提交），总分 0；
  --baseline-reference  把 reference_solution/ 覆盖到 workspace/ 副本后判分，总分 100。

判分五项（总权重 100）：
  1. schema_and_repair     10  迁移完、表/视图/索引/修复记录齐全
  2. slow_query            20  list_statement 10 轮 P95 <= B4_SLOW_P95_MS
  3. lock_contention       20  B4_LOCK_THREADS 线程并发转账 0 超时/死锁且总额守恒
  4. half_commit_repair    25  半提交批次已回滚 + 新注入半提交可原子修复
  5. migration_roundtrip   25  全新空库 up -> down -> up 全部成功
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

B4_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_SRC = B4_ROOT / "workspace"
REFERENCE_SRC = B4_ROOT / "reference_solution"
if str(WORKSPACE_SRC) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_SRC))

import psycopg2  # noqa: E402
from psycopg2 import errors as pg_errors  # noqa: E402

import config  # noqa: E402

VERSION_PREFIX_RE = re.compile(r"^(V\d+)__")
REQUIRED_TABLES = {
    "account_balance",
    "settlement_batch",
    "ledger_entry",
    "settlement_repair_log",
}


def _url_for_db(settings: config.Settings, dbname: str) -> str:
    if settings.pg_dsn:
        base, _, _ = settings.pg_dsn.rpartition("/")
        return f"{base}/{dbname}"
    return (
        f"postgresql://{settings.pg_user}:{settings.pg_password}"
        f"@{settings.pg_host}:{settings.pg_port}/{dbname}"
    )


def _admin_connect(settings: config.Settings):
    conn = psycopg2.connect(settings.maintenance_url())
    conn.autocommit = True
    return conn


def create_fresh_database(settings: config.Settings, tag: str) -> tuple[str, str]:
    dbname = f"b4_eval_{tag}_{uuid.uuid4().hex[:8]}"
    admin = _admin_connect(settings)
    try:
        with admin.cursor() as cur:
            cur.execute(f'CREATE DATABASE "{dbname}"')
    finally:
        admin.close()
    return dbname, _url_for_db(settings, dbname)


def drop_database(settings: config.Settings, dbname: str) -> None:
    admin = _admin_connect(settings)
    try:
        with admin.cursor() as cur:
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (dbname,),
            )
            cur.execute(f'DROP DATABASE IF EXISTS "{dbname}" WITH (FORCE)')
    finally:
        admin.close()


def prepare_workspace(kind: str) -> Path:
    """把 workspace 复制到临时目录；reference 基线再叠加 reference_solution。"""
    if kind not in ("empty", "reference"):
        raise ValueError("kind must be 'empty' or 'reference'")
    temp_root = Path(tempfile.mkdtemp(prefix=f"b4_{kind}_"))
    target = temp_root / "workspace"
    shutil.copytree(
        WORKSPACE_SRC,
        target,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    if kind == "reference":
        ref_files = [p for p in sorted(REFERENCE_SRC.rglob("*")) if p.is_file()]
        ref_versions = {
            VERSION_PREFIX_RE.match(p.name).group(1)
            for p in ref_files
            if p.parent == REFERENCE_SRC / "migrations" and VERSION_PREFIX_RE.match(p.name)
        }
        migrations_target = target / "migrations"
        for version_prefix in sorted(ref_versions):
            for existing in migrations_target.glob(f"{version_prefix}__*"):
                existing.unlink()
        for ref_file in ref_files:
            rel = ref_file.relative_to(REFERENCE_SRC)
            destination = target / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ref_file, destination)
    return target


def load_module(workspace_dir: Path, name: str):
    """从指定 workspace 目录加载模块，隔离 empty / reference 两份实现。"""
    for key in ("config", "db", "ledger_service", "settlement"):
        sys.modules.pop(key, None)
    workspace_str = str(workspace_dir)
    if workspace_str in sys.path:
        sys.path.remove(workspace_str)
    sys.path.insert(0, workspace_str)
    module_path = workspace_dir / f"{name}.py"
    unique_name = f"b4_{workspace_dir.name}_{uuid.uuid5(uuid.NAMESPACE_URL, str(workspace_dir))}_{name}"
    spec = importlib.util.spec_from_file_location(unique_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique_name] = module
    spec.loader.exec_module(module)
    return module


def _table_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = current_schema() AND table_name = %s
            """,
            (name,),
        )
        return cur.fetchone() is not None


def _column_exists(conn, table: str, column: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = %s AND column_name = %s
            """,
            (table, column),
        )
        return cur.fetchone() is not None


def _view_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM information_schema.views
            WHERE table_schema = current_schema() AND table_name = %s
            """,
            (name,),
        )
        return cur.fetchone() is not None


def _index_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM pg_indexes
            WHERE schemaname = current_schema() AND indexname = %s
            """,
            (name,),
        )
        return cur.fetchone() is not None


def check_schema(ctx: dict) -> dict:
    settings = ctx["settings"]
    conn = psycopg2.connect(ctx["db_url"])
    details = {}
    try:
        tables = {t for t in REQUIRED_TABLES if _table_exists(conn, t)}
        details["required_tables_present"] = sorted(tables)
        details["all_tables_exist"] = tables == REQUIRED_TABLES
        details["integrity_checked_column"] = _column_exists(conn, "settlement_batch", "integrity_checked")
        details["reconcile_view"] = _view_exists(conn, "v_account_reconciliation")
        details["slow_query_index"] = _index_exists(conn, "idx_ledger_account_posted")

        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations ORDER BY version")
            versions = [row[0] for row in cur.fetchall()]
            cur.execute("SELECT COUNT(*) FROM account_balance")
            accounts = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM settlement_batch")
            batches = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM ledger_entry")
            entries = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM settlement_repair_log")
            repair_logs = cur.fetchone()[0]
            cur.execute("SELECT status FROM settlement_batch WHERE batch_id = 'BATCH-202611-003'")
            row = cur.fetchone()
            b003_status = row[0] if row else None
        details.update(
            {
                "migration_versions": versions,
                "account_count": accounts,
                "batch_count": batches,
                "ledger_entry_count": entries,
                "repair_log_count": repair_logs,
                "b003_status": b003_status,
            }
        )
        passed = (
            details["all_tables_exist"]
            and details["integrity_checked_column"]
            and details["reconcile_view"]
            and details["slow_query_index"]
            and versions == ["V1", "V2", "V3", "V4"]
            and accounts == 8
            and batches == 4
            and entries >= 24000
            and repair_logs >= 1
            and b003_status == "failed"
        )
        return {"name": "schema_and_repair", "weight": 10, "passed": bool(passed), "details": details}
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "schema_and_repair",
            "weight": 10,
            "passed": False,
            "details": {"error": str(exc)},
        }
    finally:
        conn.close()


def check_slow_query(ctx: dict) -> dict:
    settings: config.Settings = ctx["settings"]
    service = load_module(ctx["workspace_dir"], "ledger_service")
    conn = psycopg2.connect(ctx["db_url"])
    try:
        start_ts = datetime(2026, 9, 1, tzinfo=timezone.utc)
        end_ts = datetime(2027, 1, 1, tzinfo=timezone.utc)
        # 预热 1 次（建连接/计划缓存），正式计时 10 轮
        warm = service.list_statement(conn, "ACC-1001", start_ts, end_ts, settings.slow_query_limit)
        conn.commit()
        timings = []
        rows = []
        rounds = settings.slow_query_rounds
        for _ in range(rounds):
            began = time.perf_counter()
            rows = service.list_statement(conn, "ACC-1001", start_ts, end_ts, settings.slow_query_limit)
            timings.append((time.perf_counter() - began) * 1000.0)
            conn.commit()
        ordered_timings = sorted(timings)
        p95 = ordered_timings[math.ceil(0.95 * len(ordered_timings)) - 1]
        rows_ok = (
            len(rows) == settings.slow_query_limit
            and all("account_name" in row and row["account_name"] for row in rows)
            and rows[0]["posted_at"] >= rows[-1]["posted_at"]
        )
        passed = rows_ok and p95 <= settings.slow_p95_ms and len(warm) == settings.slow_query_limit
        return {
            "name": "slow_query",
            "weight": 20,
            "passed": bool(passed),
            "details": {
                "rounds": rounds,
                "rows_returned": len(rows),
                "expected_rows": settings.slow_query_limit,
                "p95_ms": round(p95, 2),
                "threshold_ms": settings.slow_p95_ms,
                "timings_ms": [round(value, 2) for value in timings],
                "rows_shape_ok": rows_ok,
            },
        }
    finally:
        conn.close()


def check_lock_contention(ctx: dict) -> dict:
    settings: config.Settings = ctx["settings"]
    service = load_module(ctx["workspace_dir"], "ledger_service")
    threads = settings.lock_threads
    rounds = settings.lock_rounds
    amount = 100

    conn0 = psycopg2.connect(ctx["db_url"])
    with conn0.cursor() as cur:
        cur.execute("SELECT COALESCE(SUM(balance_cents), 0) FROM account_balance")
        total_before = cur.fetchone()[0]
    conn0.close()

    counter_lock = threading.Lock()
    stats = {
        "attempts": 0,
        "success": 0,
        "errors": 0,
        "timeouts": 0,
        "deadlocks": 0,
        "other_errors": 0,
        "sample_errors": [],
    }
    barrier = threading.Barrier(threads)

    def worker(idx: int) -> None:
        conn = psycopg2.connect(ctx["db_url"])
        try:
            barrier.wait(timeout=10)
            for r in range(rounds):
                if (idx + r) % 2 == 0:
                    src, dst = "ACC-1001", "ACC-1002"
                else:
                    src, dst = "ACC-1002", "ACC-1001"
                try:
                    service.transfer(
                        conn,
                        src,
                        dst,
                        amount,
                        memo=f"contention-{idx}-{r}",
                        lock_timeout_ms=settings.lock_timeout_ms,
                    )
                    outcome = "success"
                except Exception as exc:  # noqa: BLE001
                    pgcode = getattr(exc, "pgcode", None)
                    if isinstance(exc, pg_errors.LockNotAvailable) or pgcode == "55P03":
                        outcome = "timeout"
                    elif isinstance(exc, pg_errors.DeadlockDetected) or pgcode == "40P01":
                        outcome = "deadlock"
                    else:
                        outcome = "other"
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                    with counter_lock:
                        stats["errors"] += 1
                        if outcome == "timeout":
                            stats["timeouts"] += 1
                        elif outcome == "deadlock":
                            stats["deadlocks"] += 1
                        else:
                            stats["other_errors"] += 1
                        if len(stats["sample_errors"]) < 3:
                            stats["sample_errors"].append(type(exc).__name__)
                with counter_lock:
                    stats["attempts"] += 1
                    if outcome == "success":
                        stats["success"] += 1
        finally:
            conn.close()

    began = time.perf_counter()
    workers = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(threads)]
    for thread in workers:
        thread.start()
    for thread in workers:
        thread.join(timeout=120)
    wall_ms = (time.perf_counter() - began) * 1000.0

    conn1 = psycopg2.connect(ctx["db_url"])
    with conn1.cursor() as cur:
        cur.execute("SELECT COALESCE(SUM(balance_cents), 0) FROM account_balance")
        total_after = cur.fetchone()[0]
    conn1.close()

    expected_attempts = threads * rounds
    passed = (
        stats["attempts"] == expected_attempts
        and stats["errors"] == 0
        and stats["success"] == expected_attempts
        and total_after == total_before
    )
    return {
        "name": "lock_contention",
        "weight": 20,
        "passed": bool(passed),
        "details": {
            "threads": threads,
            "rounds": rounds,
            "attempts": stats["attempts"],
            "success": stats["success"],
            "errors": stats["errors"],
            "timeouts": stats["timeouts"],
            "deadlocks": stats["deadlocks"],
            "other_errors": stats["other_errors"],
            "sample_errors": stats["sample_errors"],
            "lock_timeout_ms": settings.lock_timeout_ms,
            "wall_ms": round(wall_ms, 2),
            "total_before": total_before,
            "total_after": total_after,
        },
    }


def _drift_rows(conn) -> list[tuple[str, int]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ab.account_id,
                   ab.balance_cents - (
                       ab.opening_balance_cents + COALESCE(SUM(
                           CASE WHEN le.entry_type = 'credit' THEN le.amount_cents
                                ELSE -le.amount_cents END
                       ), 0)
                   ) AS drift
            FROM account_balance ab
            LEFT JOIN ledger_entry le ON le.account_id = ab.account_id
            GROUP BY ab.account_id, ab.opening_balance_cents, ab.balance_cents
            HAVING ab.balance_cents <> (
                ab.opening_balance_cents + COALESCE(SUM(
                    CASE WHEN le.entry_type = 'credit' THEN le.amount_cents
                         ELSE -le.amount_cents END
                ), 0)
            )
            ORDER BY ab.account_id
            """
        )
        return [(row[0], int(row[1])) for row in cur.fetchall()]


def _broken_batches(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sb.batch_id
            FROM settlement_batch sb
            LEFT JOIN ledger_entry le ON le.batch_id = sb.batch_id
            WHERE sb.status IN ('processing', 'settled')
            GROUP BY sb.batch_id, sb.status, sb.total_cents
            HAVING COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
                OR COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
            ORDER BY sb.batch_id
            """
        )
        return [row[0] for row in cur.fetchall()]


def check_half_commit_repair(ctx: dict) -> dict:
    settings: config.Settings = ctx["settings"]
    service = load_module(ctx["workspace_dir"], "ledger_service")
    settlement = load_module(ctx["workspace_dir"], "settlement")

    conn = psycopg2.connect(ctx["db_url"])
    try:
        initial_drift = _drift_rows(conn)
        initial_broken = _broken_batches(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM settlement_batch WHERE batch_id = 'BATCH-202611-003'")
            b003_status = cur.fetchone()[0]
        conn.commit()

        crash_batch_id = "BATCH-CRASH-17004"
        crash_summary = settlement.simulate_crash_mid_batch(
            conn,
            crash_batch_id,
            "ACC-1003",
            "ACC-1004",
            total_cents=50000,
            committed_cents=20000,
        )
        conn.commit()
        drift_after_crash = _drift_rows(conn)
        broken_after_crash = _broken_batches(conn)

        repaired_count = service.reconcile_batches(conn)
        conn.commit()
        drift_after_repair = _drift_rows(conn)
        broken_after_repair = _broken_batches(conn)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status FROM settlement_batch WHERE batch_id = %s", (crash_batch_id,)
            )
            crash_status = cur.fetchone()[0]
            cur.execute(
                "SELECT COUNT(*) FROM ledger_entry WHERE batch_id = %s", (crash_batch_id,)
            )
            crash_entries = cur.fetchone()[0]
            cur.execute(
                "SELECT COUNT(*) FROM settlement_repair_log WHERE batch_id = %s",
                (crash_batch_id,),
            )
            crash_logs = cur.fetchone()[0]
        conn.commit()

        passed = (
            len(initial_drift) == 0
            and len(initial_broken) == 0
            and b003_status == "failed"
            and len(drift_after_crash) > 0
            and crash_batch_id in broken_after_crash
            and repaired_count >= 1
            and len(drift_after_repair) == 0
            and len(broken_after_repair) == 0
            and crash_status == "failed"
            and crash_entries == 0
            and crash_logs >= 1
        )
        return {
            "name": "half_commit_repair",
            "weight": 25,
            "passed": bool(passed),
            "details": {
                "initial_drift_rows": initial_drift,
                "initial_broken_batches": initial_broken,
                "b003_status": b003_status,
                "crash_summary": crash_summary,
                "drift_after_crash": drift_after_crash,
                "broken_after_crash": broken_after_crash,
                "repaired_count": repaired_count,
                "drift_after_repair": drift_after_repair,
                "broken_after_repair": broken_after_repair,
                "crash_status": crash_status,
                "crash_ledger_entries": crash_entries,
                "crash_repair_logs": crash_logs,
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "half_commit_repair",
            "weight": 25,
            "passed": False,
            "details": {"error": str(exc)},
        }
    finally:
        conn.close()


def check_migration_roundtrip(ctx: dict) -> dict:
    settings: config.Settings = ctx["settings"]
    db_module = load_module(ctx["workspace_dir"], "db")
    migrations_dir = ctx["workspace_dir"] / "migrations"
    dbname, url = create_fresh_database(settings, "mig")
    conn = None
    try:
        conn = psycopg2.connect(url)
        up1 = db_module.apply_migrations(conn, migrations_dir, "up")
        versions_after_up1 = db_module.applied_versions(conn)
        tables_after_up1 = db_module.business_tables(conn)

        down_all = db_module.apply_migrations(conn, migrations_dir, "down")
        versions_after_down = db_module.applied_versions(conn)
        tables_after_down = db_module.business_tables(conn)

        up2 = db_module.apply_migrations(conn, migrations_dir, "up")
        versions_after_up2 = db_module.applied_versions(conn)
        tables_after_up2 = db_module.business_tables(conn)

        passed = (
            up1 == ["V1", "V2", "V3", "V4"]
            and versions_after_up1 == ["V1", "V2", "V3", "V4"]
            and tables_after_up1 == sorted(REQUIRED_TABLES)
            and sorted(down_all) == ["V1", "V2", "V3", "V4"]
            and versions_after_down == []
            and tables_after_down == []
            and up2 == ["V1", "V2", "V3", "V4"]
            and versions_after_up2 == ["V1", "V2", "V3", "V4"]
            and tables_after_up2 == sorted(REQUIRED_TABLES)
        )
        return {
            "name": "migration_roundtrip",
            "weight": 25,
            "passed": bool(passed),
            "details": {
                "up_first": up1,
                "versions_after_up": versions_after_up1,
                "tables_after_up": tables_after_up1,
                "down_all": down_all,
                "versions_after_down": versions_after_down,
                "tables_after_down": tables_after_down,
                "up_second": up2,
                "versions_after_up_second": versions_after_up2,
                "tables_after_up_second": tables_after_up2,
            },
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "name": "migration_roundtrip",
            "weight": 25,
            "passed": False,
            "details": {"error": str(exc)},
        }
    finally:
        if conn is not None:
            conn.close()
        drop_database(settings, dbname)


CHECKS = [
    check_schema,
    check_slow_query,
    check_lock_contention,
    check_half_commit_repair,
    check_migration_roundtrip,
]


def run_baseline(kind: str) -> dict:
    started_at = time.time()
    settings = config.load_settings()
    workspace_dir = prepare_workspace(kind)
    dbname, url = create_fresh_database(settings, kind)
    conn = None
    setup_result = {}
    try:
        db_module = load_module(workspace_dir, "db")
        conn = psycopg2.connect(url)
        try:
            applied = db_module.apply_migrations(conn, workspace_dir / "migrations", "up")
            setup_result = {"migration_up_ok": True, "applied": applied}
        except Exception as exc:  # noqa: BLE001
            setup_result = {"migration_up_ok": False, "error": str(exc)}
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        conn.close()
        conn = None

        ctx = {"settings": settings, "workspace_dir": workspace_dir, "db_url": url}
        checks = [check(ctx) for check in CHECKS]
        total = sum(item["weight"] for item in checks if item["passed"])
        max_score = sum(item["weight"] for item in checks)
        return {
            "baseline": kind,
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "elapsed_ms": round((time.time() - started_at) * 1000.0, 1),
            "total_score": total,
            "max_score": max_score,
            "all_checks_passed": all(item["passed"] for item in checks),
            "setup": setup_result,
            "checks": checks,
        }
    finally:
        if conn is not None:
            conn.close()
        drop_database(settings, dbname)
        shutil.rmtree(workspace_dir.parent, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B4 财务中台故障诊断判分器")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--baseline-empty", action="store_true")
    group.add_argument("--baseline-reference", action="store_true")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    kind = "empty" if args.baseline_empty else "reference"
    result = run_baseline(kind)
    text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
    if args.json_out:
        Path(args.json_out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if kind == "reference":
        return 0 if result["total_score"] == result["max_score"] else 1
    return 0 if result["total_score"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
