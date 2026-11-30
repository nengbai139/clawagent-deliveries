"""报备接口的公共依赖。

- `get_current_reporter`：取当前报备方（**渠道方账号与转介绍人共用同一种账号**），
  身份来自统一身份模块（S2-IAM，本单先用接口桩 ⇒ 见 `app/ref/identity.py`）。
- `get_attribution_service`：取归属判定服务（本单先用接口桩 ⇒ 见 `app/ref/attribution.py`）。
"""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_session, get_settings
from app.core.config import Settings
from app.ref.attribution import AttributionService
from app.ref.identity import ReporterIdentityProvider
from app.ref.models import RefReporter
from app.ref.service import RefError, get_or_create_reporter


def get_reporter_identity_provider(request: Request) -> ReporterIdentityProvider:
    return request.app.state.ref_identity_provider


def get_attribution_service(request: Request) -> AttributionService:
    return request.app.state.ref_attribution_service


def get_current_reporter(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> RefReporter:
    """当前报备方。

    ⚠️ **数据范围**（任务书要求「报备方只能看到自己的报备」）⇒ 身份只用来确定
       「我是谁」，能看哪些数据由 `reporter_id` 过滤（在业务层做）。
    """
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise RefError("unauthenticated", "缺少访问令牌", 401)

    provider: ReporterIdentityProvider = request.app.state.ref_identity_provider
    identity = provider.resolve(token=token)
    if identity is None:
        raise RefError("invalid_token", "令牌无效或已过期", 401)

    reporter = get_or_create_reporter(session, identity=identity, settings=settings)
    if reporter.deleted_at is not None:
        raise RefError("reporter_disabled", "报备方账号不可用", 403)
    return reporter
