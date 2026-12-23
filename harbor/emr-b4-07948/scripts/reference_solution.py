"""参考解：先终止陈旧导入事务（释放行锁、回滚未提交数据），再执行 003_recover.sql。"""

from __future__ import annotations

import argparse
import time

import config
import db


def solve(dsn: str | None = None) -> dict[str, object]:
    started = time.time()
    if not db.wait_for_state("lock_holder_ready", "true", config.LOCK_WAIT_SECONDS):
        raise RuntimeError("lock_holder_ready marker not found; run prepare_task.py first")

    terminated = db.terminate_sessions(config.LOCK_APP_NAME, dsn)
    statements = db.run_migration("003_recover", "up", dsn)

    with db.connect(dsn, autocommit=True) as conn:
        db.state_set(conn, "reference_applied", "true")
        summary = {
            "patients": db.count_rows(conn, "patients"),
            "encounters": db.count_rows(conn, "encounters"),
            "diagnoses": db.count_rows(conn, "diagnoses"),
            "prescriptions": db.count_rows(conn, "prescriptions"),
            "quarantine_encounters": db.count_rows(conn, "encounters_quarantine"),
            "quarantine_diagnoses": db.count_rows(conn, "diagnoses_quarantine"),
            "quarantine_prescriptions": db.count_rows(conn, "prescriptions_quarantine"),
            "repair_log_rows": db.count_rows(conn, "emr_repair_log"),
        }
    return {
        "terminated": terminated,
        "recover_statements": statements,
        "summary": summary,
        "elapsed_seconds": round(time.time() - started, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="执行 EMR 故障恢复参考解")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    result = solve(args.dsn)
    print("reference solution done:")
    print("  stale sessions:", result["terminated"])
    print("  003_recover.sql statements:", result["recover_statements"])
    print("  post-recovery counts:", result["summary"])
    print("  elapsed_seconds:", result["elapsed_seconds"])


if __name__ == "__main__":
    main()
