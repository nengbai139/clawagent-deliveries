"""FastAPI application for the distributed-storage patch control plane."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from audit import resolve_request_id
from authz import Principal, authorize_scope, resolve_principal
from config import Settings
from db import build_engine, build_session_factory, create_all
from models import AuditLog, StorageNode
from service import apply_patch


def _extract_api_key(request: Request) -> str | None:
    authorization = request.headers.get("authorization")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token.strip():
            return token.strip()
    header_key = request.headers.get("x-api-key")
    if header_key and header_key.strip():
        return header_key.strip()
    return None


def _error_response(status_code: int, code: str, request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": code},
        headers={"X-Request-Id": request_id},
    )


def _authenticate_read(
    session: Session, api_key: str | None, required_scope: str
) -> Principal | None:
    principal = resolve_principal(session, api_key)
    authorize_scope(principal, required_scope)
    return principal


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    if settings is None:
        settings = Settings.from_env()
    if engine is None:
        engine = build_engine(settings.database_url, echo=settings.sql_echo)
    if settings.auto_create_schema:
        create_all(engine)
    session_factory = build_session_factory(engine)

    app = FastAPI(title="Distributed Storage Patch Control Plane")
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/storage/patches")
    async def post_patch(request: Request) -> JSONResponse:
        request_id = resolve_request_id(request.headers.get("x-request-id"))
        raw_body = await request.body()
        api_key = _extract_api_key(request)
        with session_factory() as session:
            result = apply_patch(
                session,
                raw_body=raw_body,
                api_key=api_key,
                request_id=request_id,
                settings=settings,
            )
        return JSONResponse(
            status_code=result.status_code,
            content=result.body,
            headers={"X-Request-Id": result.request_id},
        )

    @app.get("/api/storage/nodes")
    def list_nodes(request: Request) -> JSONResponse:
        request_id = resolve_request_id(request.headers.get("x-request-id"))
        api_key = _extract_api_key(request)
        with session_factory() as session:
            try:
                _authenticate_read(session, api_key, "patch:read")
            except HTTPException as exc:
                return _error_response(exc.status_code, str(exc.detail), request_id)
            nodes = session.execute(
                select(StorageNode).order_by(StorageNode.node_key)
            ).scalars().all()
            body: dict[str, Any] = {
                "nodes": [
                    {
                        "node_key": node.node_key,
                        "rack": node.rack,
                        "status": node.status,
                        "agent_version": node.agent_version,
                    }
                    for node in nodes
                ]
            }
        return JSONResponse(content=body, headers={"X-Request-Id": request_id})

    @app.get("/api/storage/audit")
    def list_audit(request: Request, request_id: str | None = None) -> JSONResponse:
        response_request_id = resolve_request_id(
            request.headers.get("x-request-id") or request_id
        )
        api_key = _extract_api_key(request)
        with session_factory() as session:
            try:
                _authenticate_read(session, api_key, "audit:read")
            except HTTPException as exc:
                return _error_response(
                    exc.status_code, str(exc.detail), response_request_id
                )
            statement = select(AuditLog).order_by(AuditLog.created_at)
            if request_id is not None:
                statement = statement.where(AuditLog.request_id == request_id)
            logs = session.execute(statement).scalars().all()
            body = {
                "logs": [
                    {
                        "id": log.id,
                        "request_id": log.request_id,
                        "user_id": log.user_id,
                        "action": log.action,
                        "result": log.result,
                        "detail": log.detail,
                        "created_at": log.created_at,
                    }
                    for log in logs
                ]
            }
        return JSONResponse(content=body, headers={"X-Request-Id": response_request_id})

    return app
