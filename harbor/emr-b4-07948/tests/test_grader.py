"""判分测试：对恢复后的 EMR 数据库做只读校验（期望唯一约束 / 外键已恢复、
重复病历号已确定性去重、悬挂外键已隔离、陈旧导入事务已终止并释放行锁）。"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg
import pytest


def _harbor_root() -> Path:
    env = os.environ.get("EMR_HARBOR_ROOT")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "db" / "migrations").is_dir():
            return parent
    raise RuntimeError("cannot locate harbor root (db/migrations)")


ROOT = _harbor_root()
sys.path.insert(0, str(ROOT / "scripts"))

import config  # noqa: E402
import db  # noqa: E402

EXPECTED_MRNS = {
    1: "MRN-0001",
    2: "MRN-0002",
    3: "MRN-0003",
    4: "MRN-0004",
    5: "MRN-0005",
    6: "MRN-0006",
    7: "MRN-DUP-7",
    8: "MRN-0008",
    9: "MRN-DUP-9",
    10: "MRN-0010",
    11: "MRN-DUP-11",
    12: "MRN-DUP-12",
    13: "MRN-DUP-13",
}

EXPECTED_CONSTRAINTS = {
    "uq_patients_medical_record_no",
    "fk_encounters_patient",
    "fk_diagnoses_encounter",
    "fk_prescriptions_encounter",
    "fk_prescriptions_patient",
}


def _rows(query: str, params: tuple[object, ...] = ()) -> list[tuple]:
    with db.connect(autocommit=True) as conn:
        return conn.execute(query, params).fetchall()


def _scalar(query: str, params: tuple[object, ...] = ()):
    with db.connect(autocommit=True) as conn:
        return db.query_scalar(conn, query, params)


def test_patient_count_preserved() -> None:
    assert _scalar("SELECT count(*) FROM patients") == 13


def test_unique_constraint_on_mrn_exists() -> None:
    rows = _rows(
        """
        SELECT c.conname
          FROM pg_constraint c
          JOIN pg_class t ON t.oid = c.conrelid
         WHERE c.contype = 'u'
           AND t.relname = 'patients'
           AND c.conname = 'uq_patients_medical_record_no'
        """
    )
    assert len(rows) == 1
    cols = _rows(
        """
        SELECT a.attname
          FROM pg_constraint c
          JOIN pg_class t ON t.oid = c.conrelid
          JOIN unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord) ON true
          JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
         WHERE c.contype = 'u'
           AND c.conname = 'uq_patients_medical_record_no'
         ORDER BY k.ord
        """
    )
    assert [r[0] for r in cols] == ["medical_record_no"]


def test_no_duplicate_medical_record_numbers() -> None:
    rows = _rows(
        """
        SELECT medical_record_no, count(*)
          FROM patients
         GROUP BY medical_record_no
        HAVING count(*) > 1
        """
    )
    assert rows == []


def test_duplicate_mrns_reassigned_deterministically() -> None:
    rows = _rows("SELECT id, medical_record_no FROM patients ORDER BY id")
    mapping = {int(r[0]): r[1] for r in rows}
    assert mapping == EXPECTED_MRNS


def test_unique_constraint_rejects_duplicate_insert() -> None:
    conn = db.connect(autocommit=False)
    try:
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                """
                INSERT INTO patients
                    (id, medical_record_no, full_name, birth_date, gender, phone, status)
                VALUES (999001, 'MRN-0002', '判分探针', DATE '2000-01-01', 'F', NULL, 'active')
                """
            )
    finally:
        conn.rollback()
        conn.close()


def test_repair_log_dedupe_entries() -> None:
    rows = _rows(
        """
        SELECT entity_id, detail FROM emr_repair_log
         WHERE action = 'dedupe_mrn' AND entity = 'patients'
         ORDER BY entity_id
        """
    )
    assert [int(r[0]) for r in rows] == [7, 9, 11, 12, 13]
    details = {int(r[0]): r[1] for r in rows}
    assert details[7] == "MRN-0002 -> MRN-DUP-7"
    assert details[9] == "MRN-0005 -> MRN-DUP-9"
    assert details[11] == "MRN-0005 -> MRN-DUP-11"
    assert details[12] == "MRN-0010 -> MRN-DUP-12"
    assert details[13] == "MRN-0010 -> MRN-DUP-13"


def test_orphan_encounters_quarantined() -> None:
    assert (
        _scalar(
            "SELECT count(*) FROM encounters e WHERE NOT EXISTS "
            "(SELECT 1 FROM patients p WHERE p.id = e.patient_id)"
        )
        == 0
    )
    rows = _rows("SELECT id, reason FROM encounters_quarantine ORDER BY id")
    assert [int(r[0]) for r in rows] == [101, 102]
    assert "9999" in rows[0][1]
    assert "8888" in rows[1][1]
    assert _scalar("SELECT count(*) FROM encounters") == 16


def test_orphan_diagnoses_quarantined() -> None:
    assert (
        _scalar(
            "SELECT count(*) FROM diagnoses d WHERE NOT EXISTS "
            "(SELECT 1 FROM encounters e WHERE e.id = d.encounter_id)"
        )
        == 0
    )
    rows = _rows("SELECT id, reason FROM diagnoses_quarantine ORDER BY id")
    assert [int(r[0]) for r in rows] == [201, 202]
    assert "9999" in rows[0][1]
    assert "8888" in rows[1][1]
    assert _scalar("SELECT count(*) FROM diagnoses") == 20


def test_orphan_prescriptions_quarantined() -> None:
    assert (
        _scalar(
            "SELECT count(*) FROM prescriptions p WHERE NOT EXISTS "
            "(SELECT 1 FROM encounters e WHERE e.id = p.encounter_id) OR NOT EXISTS "
            "(SELECT 1 FROM patients pt WHERE pt.id = p.patient_id)"
        )
        == 0
    )
    rows = _rows("SELECT id, reason FROM prescriptions_quarantine ORDER BY id")
    assert [int(r[0]) for r in rows] == [301, 302, 303]
    assert "9999" in rows[0][1]
    assert "9999" in rows[1][1]
    assert "8888" in rows[2][1]
    assert _scalar("SELECT count(*) FROM prescriptions") == 18


def test_quarantine_preserves_original_row_payload() -> None:
    enc = _rows(
        "SELECT patient_id, encounter_no, department, reason FROM encounters_quarantine WHERE id = 101"
    )
    assert len(enc) == 1
    assert int(enc[0][0]) == 9999
    assert enc[0][1] == "ENC-ORPH-0001"
    assert enc[0][2] == "心内科"
    assert "9999" in enc[0][3]

    diag = _rows(
        "SELECT icd_code, description, reason FROM diagnoses_quarantine WHERE id = 201"
    )
    assert len(diag) == 1
    assert diag[0][0] == "I10"
    assert diag[0][1] == "原发性高血压（悬挂外键）"
    assert "9999" in diag[0][2]

    rxs = _rows(
        "SELECT id, drug_code, dose, status, reason FROM prescriptions_quarantine ORDER BY id"
    )
    assert [r[1] for r in rxs] == ["RX9001", "RX9002", "RX9003"]
    assert [r[2] for r in rxs] == ["5mg qd", "0.5g bid", "10mg qn"]
    assert all(r[3] == "active" for r in rxs)
    assert all("missing " in r[4] for r in rxs)


def test_foreign_key_constraints_present() -> None:
    rows = _rows(
        """
        SELECT conname
          FROM pg_constraint
         WHERE contype = 'f'
           AND conname IN (
                'fk_encounters_patient',
                'fk_diagnoses_encounter',
                'fk_prescriptions_encounter',
                'fk_prescriptions_patient'
           )
        """
    )
    assert {r[0] for r in rows} == {
        "fk_encounters_patient",
        "fk_diagnoses_encounter",
        "fk_prescriptions_encounter",
        "fk_prescriptions_patient",
    }


def test_foreign_key_constraints_validated() -> None:
    rows = _rows(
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
        """
    )
    flags = {r[0]: bool(r[1]) for r in rows}
    assert set(flags) == EXPECTED_CONSTRAINTS
    assert all(flags.values())


def test_foreign_key_constraint_rejects_orphan_insert() -> None:
    conn = db.connect(autocommit=False)
    try:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute(
                """
                INSERT INTO diagnoses (id, encounter_id, icd_code, description)
                VALUES (999001, 987654, 'Z99.9', '判分探针（悬挂外键）')
                """
            )
    finally:
        conn.rollback()
        conn.close()


def test_stale_import_transaction_terminated() -> None:
    with db.connect(autocommit=True) as conn:
        sessions = db.stale_sessions(conn, config.LOCK_APP_NAME)
        assert sessions == []
        other_idle = conn.execute(
            """
            SELECT pid FROM pg_stat_activity
             WHERE datname = current_database()
               AND pid <> pg_backend_pid()
               AND state LIKE 'idle in transaction%'
            """
        ).fetchall()
        assert other_idle == []


def test_uncommitted_dirty_rows_rolled_back() -> None:
    assert _scalar("SELECT count(*) FROM patients WHERE id = 9001") == 0
    assert _scalar("SELECT count(*) FROM prescriptions WHERE id = 9001") == 0
    assert _scalar("SELECT full_name FROM patients WHERE id = 7") == "虚构患者07"
    enc = _rows("SELECT department, status FROM encounters WHERE id = 3")
    assert enc == [("呼吸内科", "discharged")]


def test_row_locks_released_after_recovery() -> None:
    with db.connect(autocommit=False) as conn:
        row = conn.execute(
            "SELECT id FROM patients WHERE id = 7 FOR UPDATE NOWAIT"
        ).fetchone()
        assert row is not None and int(row[0]) == 7
        enc_row = conn.execute(
            "SELECT id FROM encounters WHERE id = 3 FOR UPDATE NOWAIT"
        ).fetchone()
        assert enc_row is not None and int(enc_row[0]) == 3
        conn.rollback()


def test_repair_log_quarantine_entries() -> None:
    rows = _rows(
        """
        SELECT entity, count(*)
          FROM emr_repair_log
         WHERE action = 'quarantine_orphan'
         GROUP BY entity
         ORDER BY entity
        """
    )
    counts = {r[0]: int(r[1]) for r in rows}
    assert counts == {"diagnoses": 2, "encounters": 2, "prescriptions": 3}
    assert _scalar("SELECT count(*) FROM emr_repair_log WHERE action = 'quarantine_orphan'") == 7


def test_row_counts_reconcile_without_data_loss() -> None:
    enc_base = _scalar("SELECT count(*) FROM encounters")
    enc_q = _scalar("SELECT count(*) FROM encounters_quarantine")
    assert enc_base + enc_q == 18

    diag_base = _scalar("SELECT count(*) FROM diagnoses")
    diag_q = _scalar("SELECT count(*) FROM diagnoses_quarantine")
    assert diag_base + diag_q == 22

    rx_base = _scalar("SELECT count(*) FROM prescriptions")
    rx_q = _scalar("SELECT count(*) FROM prescriptions_quarantine")
    assert rx_base + rx_q == 21

    pat_base = _scalar("SELECT count(*) FROM patients")
    assert pat_base == 13
    assert _scalar("SELECT count(*) FROM emr_repair_log") == 12


def test_all_medical_record_numbers_follow_format() -> None:
    rows = _rows("SELECT id, medical_record_no FROM patients ORDER BY id")
    pattern = re.compile(r"^MRN-(\d{4}|DUP-\d+)$")
    assert len(rows) == 13
    assert all(pattern.match(r[1]) for r in rows)
    assert all(int(r[0]) != 9001 for r in rows)
