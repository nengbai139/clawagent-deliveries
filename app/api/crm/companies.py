"""企业 360 概览接口：GET /api/crm/companies/{company_id}/overview。

一次返回跨 8 个对象的摘要（company / contacts / membership / interactions /
leads / opportunities / contracts / payments）+ hidden_sections，
避免工作台企业详情页发 8 个请求。

⚠️ **权限与范围**：
  - 入口权限码 `crm.company.read`（IAM 替身，见 app/crm/scopes.py）；
  - 企业不在调用者的 org / site 范围内 ⇒ **404**（不泄露「存在但无权」）；
  - 某个对象不可读 ⇒ 该块为 **null** 且进 hidden_sections；
  - 可读但无金额权限（viewer）⇒ **金额字段整个省略**；
  - **结果不缓存**（每次都查库）。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.crm.query_budget import count_queries
from app.crm.schemas import CompanyOverviewResponse
from app.crm.scopes import (
    PERM_COMPANY_READ,
    ScopeContext,
    resolve_principal,
    resolve_scope,
)
from app.crm.service import CompanyNotFound, build_overview

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/crm/companies", tags=["crm-company-overview"])


@router.get(
    "/{company_id}/overview",
    summary="企业 360 概览（跨 8 个对象一次取齐）",
    responses={
        200: {"model": CompanyOverviewResponse, "description": "概览结果"},
        401: {"description": "未认证"},
        403: {"description": "没有该对象的读取权限"},
        404: {"description": "企业不存在或不在数据范围内"},
    },
)
def company_overview(
    company_id: str,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """企业 360 概览聚合接口。"""
    settings = request.app.state.settings

    # ⚠️ **计数范围**：从「鉴权」开始到「响应组装完成」⇒ ⇒ IAM 的那条 SQL
    #    也算进来（任务书口径）。退出 with 时计数器失效。
    with count_queries(settings.crm_overview_query_budget) as counter:
        principal = resolve_principal(request, session)
        scope: ScopeContext = resolve_scope(session, principal)

        if PERM_COMPANY_READ not in scope.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "permission_denied",
                    "message": f"缺少权限码 {PERM_COMPANY_READ}",
                },
            )
        if not scope.can_read("company"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "permission_denied", "message": "没有读取企业的权限"},
            )

        try:
            payload = build_overview(
                session,
                scope,
                company_id,
                settings,
                session_factory=request.app.state.session_factory,
                parallel=settings.crm_overview_parallel,
            )
        except CompanyNotFound:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "company_not_found", "message": "企业不存在或不在数据范围内"},
            ) from None

        # 形状校验：跑一遍 pydantic（响应体本身用**原始 payload**，以便
        # 「无金额权限时省略字段」不被 pydantic 补成 null）
        CompanyOverviewResponse.model_validate(payload)

        response.headers["X-DB-Queries"] = str(counter.count)

    if counter.exceeded:
        logger.warning(
            "企业概览 SQL 条数超预算：%s > %s", counter.count, counter.limit
        )
    return payload
