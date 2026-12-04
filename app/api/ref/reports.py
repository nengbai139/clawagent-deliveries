"""报备接口（报备方侧）。

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/ref/reports` | 提交报备（同步调用归属判定 ⇒ 返回 status + reason_code；每天最多 20 单 ⇒ 429） |
| POST | `/api/ref/reports/{id}/withdraw` | 撤回报备（释放客户标识） |
| GET  | `/api/ref/reports?status=&page=` | 本人报备列表（联系人手机号脱敏） |
| GET  | `/api/ref/reports/{id}` | 报备详情（含状态时间线） |
| PUT  | `/api/ref/reports/{id}` | 修改客户信息（**仅未受理时允许** ⇒ 受理后 409） |
| POST | `/api/ref/reports/rules/accept` | 重新同意规则版本（解除 409 RULE_REACCEPT_REQUIRED） |

数据范围：**报备方只看得到自己的报备** ⇒ 访问他人报备返回 404（不泄露存在性）。
"""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_session, get_settings
from app.api.ref.deps import get_attribution_service, get_current_reporter
from app.core.config import Settings
from app.ref.attribution import AttributionService
from app.ref.models import REPORT_STATUSES, RefReport, RefReporter
from app.ref.service import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    RefError,
    build_timeline,
    get_report_detail,
    list_events,
    list_reports,
    serialize_report,
    submit_report,
    update_report,
    withdraw_report,
)

router = APIRouter(prefix="/api/ref/reports", tags=["ref-reports"])


class ReportCreateRequest(BaseModel):
    """提交报备的请求体。"""

    customer_name: str = Field(..., min_length=1, max_length=128, description="客户企业名")
    customer_uscc: str | None = Field(
        None, max_length=32, description="统一社会信用代码（可选）"
    )
    contact_name: str = Field(..., min_length=1, max_length=64, description="联系人姓名")
    contact_mobile: str = Field(..., min_length=1, max_length=32, description="联系人手机号")
    intended_product: str = Field(..., min_length=1, max_length=64, description="意向产品")
    remark: str | None = Field(None, max_length=2000, description="备注")
    rules_version: str | None = Field(
        None, max_length=32, description="客户端当前使用的规则版本（可选）"
    )


class RefErrorResponse(BaseModel):
    """统一的机器可读错误体（`app/core/errors.py`）。"""

    code: str = Field(..., description="机器可读错误码，如 REPORT_NOT_FOUND")
    message: str = Field(..., description="给人看的说明")


def _err(code: str, description: str) -> dict:
    """OpenAPI 里的一条错误响应声明。"""
    return {
        "model": RefErrorResponse,
        "description": description,
        "content": {
            "application/json": {
                "example": {"code": code, "message": description}
            }
        },
    }


# 各路由的错误码（⇒ OpenAPI 里能直接看到 404/409/429 怎么返回）
ERRORS_UNAUTH = {
    "401": _err("unauthenticated", "缺少或无效的访问令牌"),
    "403": _err("forbidden", "身份有效但没有该操作权限"),
}
ERRORS_REPORT_NOT_FOUND = {
    **ERRORS_UNAUTH,
    "404": _err("REPORT_NOT_FOUND", "报备不存在（不是本人的报备也返回这个，不泄露存在性）"),
}
ERRORS_RULES = {
    **ERRORS_UNAUTH,
    "409": _err("RULE_REACCEPT_REQUIRED", "报备规则版本已更新，需重新同意后再提交"),
}


class ReportUpdateRequest(BaseModel):
    """修改报备（**仅未受理时可用**）。"""

    customer_name: str | None = Field(None, min_length=1, max_length=128)
    customer_uscc: str | None = Field(None, max_length=32)
    contact_name: str | None = Field(None, min_length=1, max_length=64)
    contact_mobile: str | None = Field(None, min_length=1, max_length=32)
    intended_product: str | None = Field(None, min_length=1, max_length=64)
    remark: str | None = Field(None, max_length=2000)


class RulesAcceptRequest(BaseModel):
    """重新同意规则版本。"""

    rules_version: str | None = Field(
        None, max_length=32, description="不填则同意平台当前版本"
    )


def _detail(report: RefReport, session: Session, *, mask: bool) -> dict:
    timeline = build_timeline(report, list_events(session, report_id=report.id))
    return serialize_report(report, timeline=timeline, mask=mask)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="提交报备",
    responses={
        **ERRORS_RULES,
        "429": _err("DAILY_LIMIT_EXCEEDED", "同一报备方当日提交数超过上限（默认 20 单）"),
    },
)
def create_report(
    payload: ReportCreateRequest,
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    attribution: AttributionService = Depends(get_attribution_service),
):
    """提交报备 ⇒ 同步调用归属判定服务 ⇒ 返回 `status` 与 `reason_code`。

    - 每天最多 `APP_REF_DAILY_REPORT_LIMIT` 单（默认 20）⇒ 第 21 单 **429**；
    - 规则版本不一致 ⇒ **409 `RULE_REACCEPT_REQUIRED`**。
    """
    report = submit_report(
        session,
        reporter=reporter,
        settings=settings,
        attribution=attribution,
        customer_name=payload.customer_name,
        customer_uscc=payload.customer_uscc,
        contact_name=payload.contact_name,
        contact_mobile=payload.contact_mobile,
        intended_product=payload.intended_product,
        remark=payload.remark,
        client_rules_version=payload.rules_version,
    )
    return _detail(report, session, mask=True)


@router.post(
    "/rules/accept",
    summary="重新同意报备规则版本",
    responses={
        **ERRORS_UNAUTH,
        "400": _err("RULE_VERSION_UNKNOWN", "规则版本不存在"),
    },
)
def accept_rules(
    payload: RulesAcceptRequest,
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    """报备方确认新一版规则（解除 409 `RULE_REACCEPT_REQUIRED`）。"""
    version = (payload.rules_version or settings.ref_rules_version).strip()
    if version != settings.ref_rules_version:
        raise RefError(
            "RULE_VERSION_UNKNOWN",
            f"规则版本不存在，当前版本是 {settings.ref_rules_version}",
            400,
        )
    reporter.agreed_rules_version = version
    session.commit()
    return {"status": "accepted", "rules_version": version}


@router.post(
    "/{report_id}/withdraw",
    summary="撤回报备",
    responses={
        **ERRORS_REPORT_NOT_FOUND,
        "409": _err("REPORT_NOT_WITHDRAWABLE", "当前状态不能撤回（已转化/已撤回/未受理）"),
    },
)
def withdraw(
    report_id: str,
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
):
    """撤回报备：仅 `submitted`，或 `accepted` 且**未转化**时可撤回。

    撤回后**释放客户标识** ⇒ 别的报备方可以对同一企业再报备并被受理。
    """
    report = withdraw_report(session, reporter=reporter, report_id=report_id)
    return _detail(report, session, mask=True)


@router.get(
    "",
    summary="本人报备列表",
    responses={
        **ERRORS_UNAUTH,
        "400": _err("INVALID_STATUS", "status 取值非法"),
    },
)
def list_my_reports(
    status_filter: str | None = Query(
        None, alias="status", description="按状态过滤（submitted/accepted/rejected/converted/withdrawn）"
    ),
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="每页条数"
    ),
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
):
    """本人报备列表（**只返回自己的报备**；联系人手机号脱敏显示）。"""
    if status_filter and status_filter not in REPORT_STATUSES:
        raise RefError(
            "INVALID_STATUS",
            f"status 取值非法：{status_filter}（可选：{', '.join(REPORT_STATUSES)}）",
            400,
        )
    rows, total, size = list_reports(
        session,
        reporter=reporter,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [serialize_report(row, mask=True) for row in rows],
        "page": page,
        "page_size": size,
        "total": total,
        "total_pages": math.ceil(total / size) if size else 0,
    }


@router.get(
    "/{report_id}",
    summary="报备详情",
    responses={**ERRORS_REPORT_NOT_FOUND},
)
def get_report(
    report_id: str,
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
):
    """报备详情（含状态时间线：提交 / 受理 / 保护期截止 / 转化 / 奖励状态）。

    ⚠️ **访问他人报备返回 404**（不泄露这条报备是否存在）。
    """
    report = get_report_detail(session, reporter=reporter, report_id=report_id)
    return _detail(report, session, mask=False)


@router.put(
    "/{report_id}",
    summary="修改报备客户信息",
    responses={
        **ERRORS_REPORT_NOT_FOUND,
        "409": _err("REPORT_IMMUTABLE_AFTER_ACCEPTED", "报备已受理，不能再改客户信息"),
    },
)
def update(
    report_id: str,
    payload: ReportUpdateRequest,
    reporter: RefReporter = Depends(get_current_reporter),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    attribution: AttributionService = Depends(get_attribution_service),
):
    """修改客户信息 —— **受理（accepted）之后不允许修改** ⇒ 409。

    受理后要改 ⇒ 只能先撤回报备再重新提交（重新提交按新的报备时间判定）。
    """
    report = update_report(
        session,
        reporter=reporter,
        settings=settings,
        attribution=attribution,
        report_id=report_id,
        customer_name=payload.customer_name,
        customer_uscc=payload.customer_uscc,
        contact_name=payload.contact_name,
        contact_mobile=payload.contact_mobile,
        intended_product=payload.intended_product,
        remark=payload.remark,
    )
    return _detail(report, session, mask=True)
