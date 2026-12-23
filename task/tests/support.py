"""判分测试的确定性测试数据与观测辅助（全部虚构）。"""

from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

PERF_PATIENTS = 150
PERF_ENCOUNTERS_PER_PATIENT = 3
PERF_OBS_PER_ENCOUNTER = 70
PERF_BASE_TIME = datetime(2026, 2, 1, 0, 0, 0, tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def insert_perf_dataset(engine, seed: int = 777) -> dict[str, int]:
    """向已迁移(0001)的空库写入确定性性能测试数据，并回填摘要列。"""
    rng = random.Random(seed)
    patients = []
    encounters = []
    observations = []
    enc_id = 0
    obs_id = 0
    for p in range(1, PERF_PATIENTS + 1):
        patients.append(
            (
                p,
                f"MRN-PERF-{p:04d}",
                f"PERF-PATIENT-{p:03d}",
                "1980-01-01",
                f"WARD-{p % 4}",
                _iso(PERF_BASE_TIME),
            )
        )
        for e in range(PERF_ENCOUNTERS_PER_PATIENT):
            enc_id += 1
            start = PERF_BASE_TIME + timedelta(days=p, hours=e)
            encounters.append(
                (
                    enc_id,
                    p,
                    "INPATIENT",
                    _iso(start),
                    _iso(start + timedelta(hours=12)),
                    "INTERNAL",
                )
            )
            for o in range(PERF_OBS_PER_ENCOUNTER):
                obs_id += 1
                observations.append(
                    (
                        obs_id,
                        p,
                        enc_id,
                        "HR",
                        round(rng.uniform(55.0, 110.0), 2),
                        "bpm",
                        _iso(start + timedelta(minutes=o * 10)),
                    )
                )

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO patients (id, mrn, full_name, birth_date, ward, created_at) "
                "VALUES (:id, :mrn, :name, :dob, :ward, :created)"
            ),
            [
                {
                    "id": r[0],
                    "mrn": r[1],
                    "name": r[2],
                    "dob": r[3],
                    "ward": r[4],
                    "created": r[5],
                }
                for r in patients
            ],
        )
        conn.execute(
            text(
                "INSERT INTO encounters (id, patient_id, encounter_type, started_at, ended_at, department) "
                "VALUES (:id, :pid, :etype, :started, :ended, :dept)"
            ),
            [
                {
                    "id": r[0],
                    "pid": r[1],
                    "etype": r[2],
                    "started": r[3],
                    "ended": r[4],
                    "dept": r[5],
                }
                for r in encounters
            ],
        )
        for i in range(0, len(observations), 2000):
            chunk = observations[i : i + 2000]
            conn.execute(
                text(
                    "INSERT INTO observations (id, patient_id, encounter_id, code, value, unit, observed_at) "
                    "VALUES (:id, :pid, :eid, :code, :value, :unit, :ts)"
                ),
                [
                    {
                        "id": r[0],
                        "pid": r[1],
                        "eid": r[2],
                        "code": r[3],
                        "value": r[4],
                        "unit": r[5],
                        "ts": r[6],
                    }
                    for r in chunk
                ],
            )
        conn.execute(
            text(
                "UPDATE patients SET "
                "obs_count = (SELECT COUNT(*) FROM observations o WHERE o.patient_id = patients.id), "
                "last_obs_ts = (SELECT MAX(o.observed_at) FROM observations o WHERE o.patient_id = patients.id)"
            )
        )
    return {
        "patients": len(patients),
        "encounters": len(encounters),
        "observations": len(observations),
    }


def oracle_summary(conn, patient_id: int) -> tuple[int, str | None]:
    row = conn.execute(
        text(
            "SELECT COUNT(*), MAX(observed_at) FROM observations WHERE patient_id = :pid"
        ),
        {"pid": patient_id},
    ).one()
    return int(row[0]), row[1]


def round_robin_patient_ids(count: int, offset: int = 0) -> list[int]:
    return [1 + ((offset + i) % PERF_PATIENTS) for i in range(count)]


def expected_chunk_count(item_count: int, chunk_size: int) -> int:
    if item_count <= 0:
        return 0
    return math.ceil(item_count / chunk_size)
