"""空提交桩：不访问数据库、不返回业务数据。"""

from __future__ import annotations


def get_patient_summary(conn, patient_id: int):
    return None


def get_patient_summaries(conn, patient_ids, chunk_size=None):
    return {}


def get_patient_detail(conn, patient_id: int, recent_limit=None):
    return None


def record_observation(conn, observation_id, patient_id, encounter_id, code, value, unit, observed_at):
    return None


def refresh_patient_summary(conn, patient_id: int):
    return None


def refresh_all_summaries(conn):
    return 0
