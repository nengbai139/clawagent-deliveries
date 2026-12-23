"""EMR 查询路径参考实现。

关键点：
- 患者摘要直接读取预计算列 `obs_count` / `last_obs_ts`，避免热路径扫描 observations；
- 批量查询使用分块 `IN`（每块大小来自 task.config），避免 N+1；
- 详情固定 2 条 SQL：1 条摘要 + 1 条按 observed_at 倒序 LIMIT 的最近观测；
- 写入观测时在同一事务内增量维护预计算列。
"""

from __future__ import annotations

from typing import Any, Iterable

from sqlalchemy import bindparam, text

from task.config import load_settings

SUMMARY_COLUMNS = (
    "id, mrn, full_name, birth_date, ward, obs_count, last_obs_ts, created_at"
)


def get_patient_summary(conn, patient_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        text(f"SELECT {SUMMARY_COLUMNS} FROM patients WHERE id = :pid"),
        {"pid": patient_id},
    ).first()
    return dict(row._mapping) if row is not None else None


def get_patient_summaries(
    conn,
    patient_ids: Iterable[int],
    chunk_size: int | None = None,
) -> dict[int, dict[str, Any]]:
    if chunk_size is None:
        chunk_size = load_settings().batch_chunk_size
    unique_ids = list(dict.fromkeys(int(pid) for pid in patient_ids))
    result: dict[int, dict[str, Any]] = {}
    if not unique_ids:
        return result
    stmt = text(
        f"SELECT {SUMMARY_COLUMNS} FROM patients WHERE id IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    for start in range(0, len(unique_ids), chunk_size):
        chunk = unique_ids[start : start + chunk_size]
        for row in conn.execute(stmt, {"ids": chunk}):
            mapping = dict(row._mapping)
            result[mapping["id"]] = mapping
    return result


def get_patient_detail(
    conn,
    patient_id: int,
    recent_limit: int | None = None,
) -> dict[str, Any] | None:
    if recent_limit is None:
        recent_limit = load_settings().recent_obs_limit
    summary = get_patient_summary(conn, patient_id)
    if summary is None:
        return None
    recent = conn.execute(
        text(
            "SELECT id, encounter_id, code, value, unit, observed_at "
            "FROM observations WHERE patient_id = :pid "
            "ORDER BY observed_at DESC, id DESC LIMIT :limit"
        ),
        {"pid": patient_id, "limit": recent_limit},
    ).fetchall()
    return {
        "summary": summary,
        "recent_observations": [dict(row._mapping) for row in recent],
    }


def record_observation(
    conn,
    observation_id: int,
    patient_id: int,
    encounter_id: int,
    code: str,
    value: float,
    unit: str,
    observed_at: str,
) -> dict[str, Any] | None:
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
    conn.execute(
        text(
            "UPDATE patients SET "
            "obs_count = obs_count + 1, "
            "last_obs_ts = CASE "
            "WHEN last_obs_ts IS NULL OR last_obs_ts < :ts THEN :ts "
            "ELSE last_obs_ts END "
            "WHERE id = :pid"
        ),
        {"pid": patient_id, "ts": observed_at},
    )
    return get_patient_summary(conn, patient_id)


def refresh_patient_summary(conn, patient_id: int) -> dict[str, Any] | None:
    conn.execute(
        text(
            "UPDATE patients SET "
            "obs_count = (SELECT COUNT(*) FROM observations o WHERE o.patient_id = :pid), "
            "last_obs_ts = (SELECT MAX(o.observed_at) FROM observations o "
            "WHERE o.patient_id = :pid) "
            "WHERE id = :pid"
        ),
        {"pid": patient_id},
    )
    return get_patient_summary(conn, patient_id)


def refresh_all_summaries(conn) -> int:
    result = conn.execute(
        text(
            "UPDATE patients SET "
            "obs_count = (SELECT COUNT(*) FROM observations o WHERE o.patient_id = patients.id), "
            "last_obs_ts = (SELECT MAX(o.observed_at) FROM observations o "
            "WHERE o.patient_id = patients.id)"
        )
    )
    return int(result.rowcount or 0)
