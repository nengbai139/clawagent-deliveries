"""从空库重建任务现场：重置库 -> 001_init -> seed_data -> 002_fault_inject（+锁持有者）。"""

from __future__ import annotations

import argparse
import time

import db
import fault_inject
import seed_data
import config


def prepare(dsn: str | None = None, spawn_lock_holder: bool = True) -> dict[str, object]:
    started = time.time()
    target = db.reset_database(dsn)
    init_stmts = db.run_migration("001_init", "up", target)
    with db.connect(target, autocommit=True) as conn:
        seeded = seed_data.seed(conn)
    fault_inject.inject_sql(target)
    lock_ready = False
    if spawn_lock_holder:
        fault_inject.spawn_lock_holder(target)
        lock_ready = fault_inject.wait_lock_holder_ready(timeout=config.LOCK_WAIT_SECONDS)
        if not lock_ready:
            raise RuntimeError("lock holder did not become ready")
    return {
        "dsn": target,
        "init_statements": init_stmts,
        "seeded": seeded,
        "lock_holder_ready": lock_ready,
        "prepare_seconds": round(time.time() - started, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="准备 EMR 故障诊断与恢复任务现场")
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--no-lock-holder", action="store_true")
    args = parser.parse_args()
    summary = prepare(args.dsn, spawn_lock_holder=not args.no_lock_holder)
    print(
        "prepared:",
        {
            "init_statements": summary["init_statements"],
            "seeded": summary["seeded"],
            "lock_holder_ready": summary["lock_holder_ready"],
            "prepare_seconds": summary["prepare_seconds"],
        },
    )


if __name__ == "__main__":
    main()
