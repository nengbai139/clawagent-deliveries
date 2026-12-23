"""基线试做 API：只实现端点功能，未实现缓存回填/失效语义。"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from task.config import load_settings
from task.db import build_engine

from .cache_layer import TTLCache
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


def create_app(engine=None, cache=None, settings=None) -> FastAPI:
    settings = settings or load_settings()
    engine = engine or build_engine(settings.database_url)
    cache = cache or TTLCache(
        ttl_seconds=settings.cache_ttl_seconds,
        max_entries=settings.cache_max_entries,
    )
    app = FastAPI(title="EMR Baseline Naive Attempt")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/v1/patients/{patient_id}/summary")
    def summary(patient_id: int) -> dict:
        with engine.connect() as conn:
            row = query_path.get_patient_summary(conn, patient_id)
        if row is None:
            raise HTTPException(status_code=404, detail="patient_not_found")
        return row

    @app.get("/api/v1/patients/{patient_id}/detail")
    def detail(patient_id: int) -> dict:
        with engine.connect() as conn:
            row = query_path.get_patient_detail(
                conn, patient_id, recent_limit=settings.recent_obs_limit
            )
        if row is None:
            raise HTTPException(status_code=404, detail="patient_not_found")
        return row

    @app.post("/api/v1/patients/summaries")
    def batch(payload: BatchSummariesIn) -> dict:
        with engine.connect() as conn:
            rows = query_path.get_patient_summaries(conn, payload.patient_ids)
        items = {str(pid): row for pid, row in rows.items()}
        missing = [pid for pid in payload.patient_ids if pid not in rows]
        return {"items": items, "missing_ids": missing}

    @app.post("/api/v1/observations", status_code=201)
    def create_observation(payload: ObservationIn):
        try:
            with engine.begin() as conn:
                if query_path.get_patient_summary(conn, payload.patient_id) is None:
                    raise HTTPException(status_code=404, detail="patient_not_found")
                row = query_path.record_observation(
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
        return JSONResponse(
            status_code=201, content={"status": "recorded", "summary": row}
        )

    return app
