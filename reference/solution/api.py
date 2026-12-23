"""EMR 性能与容量工程的 HTTP API 参考实现。"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from task.config import Settings, load_settings
from task.db import build_engine

from .cache_layer import CACHE_MISS, TTLCache
from . import query_path


class ObservationIn(BaseModel):
    observation_id: int
    patient_id: int
    encounter_id: int
    code: str
    value: float
    unit: str
    observed_at: str


class BatchSummariesIn(BaseModel):
    patient_ids: list[int] = Field(default_factory=list)


def create_app(
    engine=None,
    cache: TTLCache | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    engine = engine or build_engine(settings.database_url)
    if cache is None:
        cache = TTLCache(
            ttl_seconds=settings.cache_ttl_seconds,
            max_entries=settings.cache_max_entries,
        )

    app = FastAPI(title="EMR Performance & Capacity Reference")
    app.state.engine = engine
    app.state.cache = cache
    app.state.settings = settings

    def _summary_key(patient_id: int) -> str:
        return f"patient:{patient_id}:summary"

    def _detail_key(patient_id: int) -> str:
        return f"patient:{patient_id}:detail"

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "cache": cache.stats()}

    @app.get("/api/v1/patients/{patient_id}/summary")
    def patient_summary(patient_id: int) -> dict:
        key = _summary_key(patient_id)
        cached = cache.get(key)
        if cached is not CACHE_MISS:
            return cached
        with engine.connect() as conn:
            summary = query_path.get_patient_summary(conn, patient_id)
        if summary is None:
            raise HTTPException(status_code=404, detail="patient_not_found")
        cache.set(key, summary)
        return summary

    @app.get("/api/v1/patients/{patient_id}/detail")
    def patient_detail(patient_id: int) -> dict:
        key = _detail_key(patient_id)
        cached = cache.get(key)
        if cached is not CACHE_MISS:
            return cached
        with engine.connect() as conn:
            detail = query_path.get_patient_detail(
                conn, patient_id, recent_limit=settings.recent_obs_limit
            )
        if detail is None:
            raise HTTPException(status_code=404, detail="patient_not_found")
        cache.set(key, detail)
        return detail

    @app.post("/api/v1/patients/summaries")
    def batch_summaries(payload: BatchSummariesIn) -> dict:
        requested = list(dict.fromkeys(payload.patient_ids))
        with engine.connect() as conn:
            rows = query_path.get_patient_summaries(
                conn, requested, chunk_size=settings.batch_chunk_size
            )
        items = {str(pid): row for pid, row in rows.items()}
        missing = [pid for pid in requested if pid not in rows]
        return {"items": items, "missing_ids": missing}

    @app.post("/api/v1/observations", status_code=201)
    def create_observation(payload: ObservationIn):
        try:
            with engine.begin() as conn:
                if query_path.get_patient_summary(conn, payload.patient_id) is None:
                    raise HTTPException(status_code=404, detail="patient_not_found")
                summary = query_path.record_observation(
                    conn,
                    observation_id=payload.observation_id,
                    patient_id=payload.patient_id,
                    encounter_id=payload.encounter_id,
                    code=payload.code,
                    value=payload.value,
                    unit=payload.unit,
                    observed_at=payload.observed_at,
                )
        except IntegrityError:
            raise HTTPException(status_code=400, detail="encounter_not_found")
        cache.invalidate(_summary_key(payload.patient_id))
        cache.invalidate(_detail_key(payload.patient_id))
        return JSONResponse(
            status_code=201,
            content={"status": "recorded", "summary": summary},
        )

    return app
