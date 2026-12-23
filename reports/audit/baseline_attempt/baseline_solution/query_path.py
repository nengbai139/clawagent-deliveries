"""基线试做查询路径：功能正确，但实时聚合、逐条查询（N+1）。"""

from __future__ import annotations

from sqlalchemy import text

SUMMARY_SQL = (
    "SELECT p.id, p.mrn, p.full_name, p.birth_date, p.ward, "
    "(SELECT COUNT(*) FROM observations o WHERE o.patient_id = p.id) AS obs_count, "
    "(SELECT MAX(o.observed_at) FROM observations o WHERE o.patient_id = p.id) AS last_obs_ts, "
    "p.created_at FROM patients p WHERE p.id = :pid"
)


def get_patient_summary(conn, patient_id: int):
    row = conn.execute(text(SUMMARY_SQL), {"pid": patient_id}).first()
    return dict(row._mapping) if row is not None else None


def get_patient_summaries(conn, patient_ids, chunk_size=None):
    result = {}
    for pid in dict.fromkeys(int(p) for p in patient_ids):
        summary = get_patient_summary(conn, pid)
        if summary is not None:
            result[pid] = summary
    return result


def get_patient_detail(conn, patient_id: int, recent_limit=None):
    summary = get_patient_summary(conn, patient_id)
    if summary is None:
        return None
    limit = recent_limit if recent_limit is not None else 10
    rows = conn.execute(
        text(
            "SELECT id, encounter_id, code, value, unit, observed_at "
            "FROM observations WHERE patient_id = :pid "
            "ORDER BY observed_at DESC, id DESC LIMIT :limit"
        ),
        {"pid": patient_id, "limit": limit},
    ).fetchall()
    return {
        "summary": summary,
        "recent_observations": [dict(r._mapping) for r in rows],
    }


def record_observation(conn, observation_id, patient_id, encounter_id, code, value, unit, observed_at):
    conn.execute(
        text(
            "INSERT INTO observations "
            "(id, patient_id, encounter_id, code, value, unit, observed_at) "
            "VALUES (:id, :pid, :eid, :code, :value, :unit, :ts)"
        ),
        {
            "id": observation_id,
            "pid": patient_id,
            "eid": encounter_id,
            "code": code,
            "value": value,
            "unit": unit,
            "ts": observed_at,
        },
    )
    return get_patient_summary(conn, patient_id)


def refresh_patient_summary(conn, patient_id: int):
    return get_patient_summary(conn, patient_id)


def refresh_all_summaries(conn):
    rows = conn.execute(text("SELECT id FROM patients")).fetchall()
    return len(rows)
