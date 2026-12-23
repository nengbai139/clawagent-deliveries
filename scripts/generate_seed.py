#!/usr/bin/env python3
"""确定性生成虚构 EMR 种子 SQL（task/migrations/002_seed.sql）。

全部患者为虚构编号（TEST-PATIENT-NNN / MRN-TEST-NNNN），不含真实姓名、
手机号、证件号、病历号或任何真实生产数据。
"""

from __future__ import annotations

import argparse
import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 20261223
PATIENT_COUNT = 30
ENCOUNTERS_PER_PATIENT = 2
OBSERVATIONS_PER_ENCOUNTER = 50
WARDS = ("WARD-A", "WARD-B", "WARD-C")
DEPARTMENTS = ("CARDIOLOGY", "INTERNAL", "ENDOCRINOLOGY")
ENCOUNTER_TYPES = ("INPATIENT", "OUTPATIENT")
OBS_SPECS = (
    ("HR", "bpm", 55.0, 110.0),
    ("SBP", "mmHg", 95.0, 165.0),
    ("DBP", "mmHg", 55.0, 100.0),
    ("TEMP", "C", 35.8, 38.5),
    ("SPO2", "%", 91.0, 100.0),
    ("GLU", "mmol/L", 3.5, 11.0),
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "task" / "migrations" / "002_seed.sql"


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def build_seed_sql(seed: int = SEED) -> str:
    rng = random.Random(seed)
    base = datetime(2026, 1, 1, 8, 0, 0, tzinfo=timezone.utc)

    patients: list[tuple] = []
    encounters: list[tuple] = []
    observations: list[tuple] = []

    enc_id = 0
    obs_id = 0
    for p in range(1, PATIENT_COUNT + 1):
        birth_year = 1950 + (p * 7) % 61
        birth_month = 1 + (p * 5) % 12
        birth_day = 1 + (p * 3) % 28
        created = base + timedelta(days=p)
        patients.append(
            (
                p,
                f"MRN-TEST-{p:04d}",
                f"TEST-PATIENT-{p:03d}",
                f"{birth_year:04d}-{birth_month:02d}-{birth_day:02d}",
                WARDS[p % len(WARDS)],
                created.isoformat().replace("+00:00", "Z"),
            )
        )
        for e in range(ENCOUNTERS_PER_PATIENT):
            enc_id += 1
            start = base + timedelta(days=p * 3 + e * 2, hours=(p + e) % 8)
            end = start + timedelta(days=1, hours=4)
            encounters.append(
                (
                    enc_id,
                    p,
                    ENCOUNTER_TYPES[(p + e) % len(ENCOUNTER_TYPES)],
                    _iso(start),
                    _iso(end),
                    DEPARTMENTS[(p + e) % len(DEPARTMENTS)],
                )
            )
            for o in range(OBSERVATIONS_PER_ENCOUNTER):
                obs_id += 1
                code, unit, lo, hi = OBS_SPECS[(p + e + o) % len(OBS_SPECS)]
                value = round(rng.uniform(lo, hi), 2)
                ts = start + timedelta(minutes=o * 15)
                observations.append(
                    (obs_id, p, enc_id, code, value, unit, _iso(ts))
                )

    lines: list[str] = [
        "-- 由 scripts/generate_seed.py 确定性生成（seed=20261223）。",
        "-- 全部数据为虚构测试数据：姓名 TEST-PATIENT-*、病历号 MRN-TEST-*。",
        "-- 请勿手改；改生成器后重新运行脚本。",
        "",
        "DELETE FROM observations;",
        "DELETE FROM encounters;",
        "DELETE FROM patients;",
        "",
    ]

    def emit_insert(table: str, columns: str, rows: list[tuple], chunk: int = 50) -> None:
        for i in range(0, len(rows), chunk):
            part = rows[i : i + chunk]
            values = ",\n".join(
                "(" + ", ".join(_sql_literal(v) for v in row) + ")" for row in part
            )
            lines.append(f"INSERT INTO {table} ({columns}) VALUES\n{values};")

    emit_insert(
        "patients",
        "id, mrn, full_name, birth_date, ward, created_at",
        patients,
    )
    emit_insert(
        "encounters",
        "id, patient_id, encounter_type, started_at, ended_at, department",
        encounters,
    )
    emit_insert(
        "observations",
        "id, patient_id, encounter_id, code, value, unit, observed_at",
        observations,
    )
    lines.extend(
        [
            "",
            "-- 回填预计算容量列（obs_count / last_obs_ts）。",
            "UPDATE patients SET",
            "  obs_count = (SELECT COUNT(*) FROM observations o WHERE o.patient_id = patients.id),",
            "  last_obs_ts = (SELECT MAX(o.observed_at) FROM observations o WHERE o.patient_id = patients.id);",
            "",
        ]
    )
    return "\n".join(lines)


def _sql_literal(value: object) -> str:
    if isinstance(value, (int, float)):
        return repr(value)
    text = str(value).replace("'", "''")
    return f"'{text}'"


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="只比较已提交文件是否一致")
    args = parser.parse_args()

    content = build_seed_sql()
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    shown = _display_path(args.out)
    if args.check:
        current = args.out.read_text(encoding="utf-8")
        if current != content:
            print(f"SEED DRIFT: {shown} 与生成器输出不一致 sha256={digest}")
            return 1
        print(f"SEED OK: {shown} sha256={digest} bytes={len(content.encode('utf-8'))}")
        return 0

    args.out.write_text(content, encoding="utf-8")
    print(
        f"wrote {shown} patients={PATIENT_COUNT} "
        f"encounters={PATIENT_COUNT * ENCOUNTERS_PER_PATIENT} "
        f"observations={PATIENT_COUNT * ENCOUNTERS_PER_PATIENT * OBSERVATIONS_PER_ENCOUNTER} "
        f"sha256={digest}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
