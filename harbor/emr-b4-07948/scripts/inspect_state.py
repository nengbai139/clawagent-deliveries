"""打印当前数据库状态摘要（JSON），供里程碑检查点与排障使用。"""

from __future__ import annotations

import argparse
import json

import psycopg

import config
import db


def inspect(dsn: str | None = None) -> dict[str, object]:
    with db.connect(dsn, autocommit=True) as conn:
        counts = {
            "patients": db.count_rows(conn, "patients"),
            "encounters": db.count_rows(conn, "encounters"),
            "diagnoses": db.count_rows(conn, "diagnoses"),
            "prescriptions": db.count_rows(conn, "prescriptions"),
            "encounters_quarantine": db.count_rows(conn, "encounters_quarantine"),
            "diagnoses_quarantine": db.count_rows(conn, "diagnoses_quarantine"),
            "prescriptions_quarantine": db.count_rows(conn, "prescriptions_quarantine"),
            "emr_repair_log": db.count_rows(conn, "emr_repair_log"),
        }
        duplicate_groups = conn.execute(
            """
            SELECT medical_record_no, array_agg(id ORDER BY id)
              FROM patients GROUP BY medical_record_no
             HAVING count(*) > 1 ORDER BY medical_record_no
            """
        ).fetchall()
        orphan_counts = {
            "encounters_missing_patient": db.query_scalar(
                conn,
                "SELECT count(*) FROM encounters e WHERE NOT EXISTS "
                "(SELECT 1 FROM patients p WHERE p.id = e.patient_id)",
            ),
            "diagnoses_missing_encounter": db.query_scalar(
                conn,
                "SELECT count(*) FROM diagnoses d WHERE NOT EXISTS "
                "(SELECT 1 FROM encounters e WHERE e.id = d.encounter_id)",
            ),
            "prescriptions_missing_refs": db.query_scalar(
                conn,
                "SELECT count(*) FROM prescriptions p WHERE NOT EXISTS "
                "(SELECT 1 FROM encounters e WHERE e.id = p.encounter_id) OR NOT EXISTS "
                "(SELECT 1 FROM patients pt WHERE pt.id = p.patient_id)",
            ),
        }
        constraints = {
            row[0]: row[1]
            for row in conn.execute(
                """
                SELECT conname, convalidated
                  FROM pg_constraint
                 WHERE conname IN (
                    'uq_patients_medical_record_no',
                    'fk_encounters_patient',
                    'fk_diagnoses_encounter',
                    'fk_prescriptions_encounter',
                    'fk_prescriptions_patient'
                 )
                 ORDER BY conname
                """
            ).fetchall()
        }
        repair_log = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT action, count(*) FROM emr_repair_log GROUP BY action ORDER BY action"
            ).fetchall()
        }
        stale = db.stale_sessions(conn, config.LOCK_APP_NAME)
        dirty = {
            "patient_9001": db.query_scalar(
                conn, "SELECT count(*) FROM patients WHERE id = 9001"
            ),
            "prescription_9001": db.query_scalar(
                conn, "SELECT count(*) FROM prescriptions WHERE id = 9001"
            ),
            "patient_7_name": db.query_scalar(
                conn, "SELECT full_name FROM patients WHERE id = 7"
            ),
            "encounter_3": conn.execute(
                "SELECT department, status FROM encounters WHERE id = 3"
            ).fetchone(),
            "patient_7_mrn": db.query_scalar(
                conn, "SELECT medical_record_no FROM patients WHERE id = 7"
            ),
        }
        state = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT key, value FROM emr_task_state ORDER BY key"
            ).fetchall()
        }

    lock_free = None
    try:
        with db.connect(dsn, autocommit=False) as tx_conn:
            tx_conn.execute("SELECT id FROM patients WHERE id = 7 FOR UPDATE NOWAIT")
            tx_conn.rollback()
            lock_free = True
    except psycopg.errors.LockNotAvailable:
        lock_free = False

    return {
        "counts": counts,
        "duplicate_mrn_groups": [[r[0], list(r[1])] for r in duplicate_groups],
        "orphan_counts": orphan_counts,
        "constraints": constraints,
        "repair_log": repair_log,
        "stale_sessions": stale,
        "dirty_rows": {
            **dirty,
            "encounter_3": list(dirty["encounter_3"]) if dirty["encounter_3"] else None,
        },
        "patient_7_lock_free": lock_free,
        "task_state": state,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="输出 EMR 数据库状态摘要")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    print(json.dumps(inspect(args.dsn), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
