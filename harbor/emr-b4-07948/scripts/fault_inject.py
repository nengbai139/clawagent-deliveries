"""故障注入入口：执行 002_fault_inject.sql，并（可选）拉起锁持有者进程。"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import db
import config


def inject_sql(dsn: str | None = None) -> int:
    return db.run_migration("002_fault_inject", "up", dsn)


def spawn_lock_holder(dsn: str | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    if dsn:
        env["EMR_PG_DSN"] = dsn
    script = Path(__file__).resolve().parent / "lock_holder.py"
    log_dir = config.PG_DATA_DIR
    if not dsn:
        log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "lock_holder.log"
    log_file = open(log_path, "ab")
    proc = subprocess.Popen(
        [sys.executable, str(script)],
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    return proc


def wait_lock_holder_ready(timeout: float | None = None) -> bool:
    return db.wait_for_state("lock_holder_ready", "true", timeout)


def main() -> int:
    parser = argparse.ArgumentParser(description="注入 EMR 三类故障")
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--no-lock-holder", action="store_true")
    args = parser.parse_args()

    statements = inject_sql(args.dsn)
    with db.connect(args.dsn, autocommit=True) as conn:
        dup_groups = conn.execute(
            """
            SELECT medical_record_no, array_agg(id ORDER BY id)
              FROM patients GROUP BY medical_record_no
             HAVING count(*) > 1 ORDER BY medical_record_no
            """
        ).fetchall()
        orphan_counts = {}
        for table, fk_col, ref_table in [
            ("encounters", "patient_id", "patients"),
            ("diagnoses", "encounter_id", "encounters"),
            ("prescriptions", "encounter_id", "encounters"),
        ]:
            orphan_counts[table] = db.query_scalar(
                conn,
                f"SELECT count(*) FROM {table} t "
                f"WHERE NOT EXISTS (SELECT 1 FROM {ref_table} r WHERE r.id = t.{fk_col})",
            )

    print(f"002_fault_inject.sql executed ({statements} statements)")
    print("duplicate_mrn_groups:", [(r[0], r[1]) for r in dup_groups])
    print("orphan_counts:", orphan_counts)

    if not args.no_lock_holder:
        pid_before = None
        spawn_lock_holder(args.dsn)
        ok = wait_lock_holder_ready()
        with db.connect(args.dsn, autocommit=True) as conn:
            pid_before = db.query_scalar(
                conn, "SELECT value FROM emr_task_state WHERE key = 'lock_holder_pid'"
            )
        if not ok:
            print("lock_holder did not become ready in time", file=sys.stderr)
            return 1
        print(f"lock_holder ready (backend_pid={pid_before})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
