"""确定性虚构种子数据生成器。

所有姓名/证件/联系方式均为程序生成的虚构占位值（虚构患者NN、1380000NNNN），
不对应任何真实个人、医院或生产数据。
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone

import db

TZ = timezone(timedelta(hours=8))
BASE_TS = datetime(2026, 1, 1, 8, 0, 0, tzinfo=TZ)
DEPARTMENTS = ["内科", "外科", "呼吸内科", "心内科", "儿科", "妇产科"]
ICD_CODES = ["I10", "J18.9", "E11.9", "K21.9", "N39.0"]
DOSES = ["5mg qd", "0.25g tid", "10mg qn"]
RX_STATUS = ["active", "stopped", "completed"]


def generate_seed() -> dict[str, list[tuple[object, ...]]]:
    patients = []
    for i in range(1, 13):
        patients.append(
            (
                i,
                f"MRN-{i:04d}",
                f"虚构患者{i:02d}",
                date(1950, 1, 1) + timedelta(days=1300 * i),
                ["F", "M", "X"][i % 3],
                f"1380000{i:04d}",
                "active",
                BASE_TS + timedelta(hours=i),
            )
        )

    encounters = []
    for i in range(1, 17):
        encounters.append(
            (
                i,
                ((i - 1) % 12) + 1,
                f"ENC-2026-{i:04d}",
                DEPARTMENTS[(i - 1) % len(DEPARTMENTS)],
                "discharged" if i % 3 == 0 else "open",
                datetime(2026, 2, 1, 9, 0, 0, tzinfo=TZ) + timedelta(days=i - 1),
            )
        )

    diagnoses = []
    for i in range(1, 21):
        code = ICD_CODES[(i - 1) % len(ICD_CODES)]
        diagnoses.append(
            (
                i,
                ((i - 1) % 16) + 1,
                code,
                f"虚构诊断{i:02d}（{code}）",
                datetime(2026, 2, 2, 10, 0, 0, tzinfo=TZ) + timedelta(hours=i),
            )
        )

    prescriptions = []
    for i in range(1, 19):
        encounter_id = ((i - 1) % 16) + 1
        patient_id = ((encounter_id - 1) % 12) + 1
        prescriptions.append(
            (
                i,
                encounter_id,
                patient_id,
                f"RX{1000 + i}",
                DOSES[(i - 1) % len(DOSES)],
                RX_STATUS[(i - 1) % len(RX_STATUS)],
                datetime(2026, 2, 3, 11, 0, 0, tzinfo=TZ) + timedelta(minutes=i),
            )
        )

    return {
        "patients": patients,
        "encounters": encounters,
        "diagnoses": diagnoses,
        "prescriptions": prescriptions,
    }


def seed(conn) -> dict[str, int]:
    data = generate_seed()
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO patients
                (id, medical_record_no, full_name, birth_date, gender, phone, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            data["patients"],
        )
        cur.executemany(
            """
            INSERT INTO encounters
                (id, patient_id, encounter_no, department, status, admitted_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            data["encounters"],
        )
        cur.executemany(
            """
            INSERT INTO diagnoses
                (id, encounter_id, icd_code, description, created_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            data["diagnoses"],
        )
        cur.executemany(
            """
            INSERT INTO prescriptions
                (id, encounter_id, patient_id, drug_code, dose, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            data["prescriptions"],
        )
    if not conn.autocommit:
        conn.commit()
    return {name: len(rows) for name, rows in data.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="写入确定性虚构 EMR 种子数据")
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args()
    with db.connect(args.dsn, autocommit=True) as conn:
        counts = seed(conn)
    print("seeded rows:", counts)


if __name__ == "__main__":
    main()
