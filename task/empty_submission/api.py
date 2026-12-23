"""空提交桩 API：所有业务端点返回 501。"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .cache_layer import TTLCache


def create_app(engine=None, cache=None, settings=None) -> FastAPI:
    app = FastAPI(title="EMR Empty Submission Stub")
    app.state.engine = engine
    app.state.cache = cache or TTLCache()
    app.state.settings = settings

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "stub": True}

    def _not_implemented():
        return JSONResponse(
            status_code=501, content={"detail": "not_implemented_stub"}
        )

    @app.get("/api/v1/patients/{patient_id}/summary")
    def patient_summary(patient_id: int):
        return _not_implemented()

    @app.get("/api/v1/patients/{patient_id}/detail")
    def patient_detail(patient_id: int):
        return _not_implemented()

    @app.post("/api/v1/patients/summaries")
    def batch_summaries(payload: dict):
        return _not_implemented()

    @app.post("/api/v1/observations")
    def create_observation(payload: dict):
        return _not_implemented()

    return app
