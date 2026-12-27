"""FastAPI entrypoint for the synthetic storage patch control plane."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.engine import Engine

from authz import AUDIT_SCOPE, READ_SCOPE, has_scope, resolve_principal
from config import Settings
from db import build_engine, build_session_factory, create_all
from models import AuditLog
from service import apply_patch, list_storage_nodes


def extract_api_key(request: Request) -> str | None:
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return token
    header_key = request.headers.get("x-api-key")
    if header_key and header_key.strip():
        return header_key.strip()
    return None


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    resolved_engine = engine or build_engine(
        resolved_settings.database_url, echo=resolved_settings.sql_echo
    )
    if resolved_settings.auto_create_schema:
        create_all(resolved_engine)
    sessions = build_session_factory(resolved_engine)

    app = FastAPI(
        title="Distributed Storage Patch Control Plane",
        version="1.0.0",
        description="Synthetic benchmark API for security-patching scenarios.",
    )
    app.state.settings = resolved_settings
    app.state.engine = resolved_engine

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/storage/patches")
    async def post_patch(request: Request) -> JSONResponse:
        raw_body = await request.body()
        api_key = extract_api_key(request)
        request_id_header = request.headers.get("x-request-id")
        with sessions() as session:
            try:
                result = apply_patch(
                    session,
                    resolved_settings,
                    api_key=api_key,
                    request_id_header=request_id_header,
                    raw_body=raw_body,
                )
                session.commit()
            except Exception:
                session.rollback()
                raise
        response = JSONResponse(status_code=result.status_code, content=result.body)
        response.headers["X-Request-Id"] = result.body["request_id"]
        return response

    @app.get("/api/storage/nodes")
    def get_nodes(request: Request) -> JSONResponse:
        api_key = extract_api_key(request)
        with sessions() as session:
            principal = resolve_principal(session, api_key)
            if not has_scope(principal, READ_SCOPE):
                status_code = 401 if principal is None else 403
                code = "unauthorized" if principal is None else "forbidden"
                return JSONResponse(status_code=status_code, content={"error": code})
            assert principal is not None
            return JSONResponse(content={"nodes": list_storage_nodes(session, principal)})

    @app.get("/api/storage/audit")
    def get_audit(request: Request, request_id: str | None = None) -> JSONResponse:
        api_key = extract_api_key(request)
        with sessions() as session:
            principal = resolve_principal(session, api_key)
            if not has_scope(principal, AUDIT_SCOPE):
                status_code = 401 if principal is None else 403
                code = "unauthorized" if principal is None else "forbidden"
                return JSONResponse(status_code=status_code, content={"error": code})
            query = select(AuditLog).order_by(AuditLog.created_at, AuditLog.id)
            if request_id is not None:
                query = query.where(AuditLog.request_id == request_id)
            rows = session.scalars(query).all()
            logs: list[dict[str, Any]] = [
                {
                    "id": row.id,
                    "request_id": row.request_id,
                    "user_id": row.user_id,
                    "action": row.action,
                    "result": row.result,
                    "detail": row.detail,
                    "created_at": row.created_at,
                }
                for row in rows
            ]
            return JSONResponse(content={"audit": logs})

    return app
