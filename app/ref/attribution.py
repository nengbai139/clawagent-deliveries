"""归属判定服务的**接口桩**（客户企业该归谁）。

⚠️ **本单不做归属判定本身**（那在 CRM / 商机流转侧）⇒ 本单只定义调用口径与
   接口桩：提交报备后**同步**调用一次判定服务，返回 `status` 与 `reason_code`。

判定服务返回的三种结果：
- `accepted`  ：客户归该报备方（并给出保护期截止时间）；
- `rejected`  ：客户已归其它报备方（`reason_code` 说明原因）；
- `submitted` ：判定服务暂时给不出结论（留待人工/后续流程处理）。

真实实现（CRM / 商机流转侧）只要满足 `AttributionService` 协议即可，
接口层与业务层不用改（对接点见 `docs/orders/2913.md`）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ref.models import (
    REPORT_STATUS_ACCEPTED,
    REPORT_STATUS_REJECTED,
    RefReport,
    utcnow,
)

# reason_code 取值
REASON_ATTRIBUTED = "ATTRIBUTED"
REASON_CUSTOMER_ALREADY_OWNED = "CUSTOMER_ALREADY_OWNED"
REASON_PENDING_REVIEW = "PENDING_REVIEW"


@dataclass(frozen=True)
class AttributionDecision:
    """归属判定结果。"""

    status: str
    reason_code: str
    customer_key: str
    protection_period_end_at: datetime | None = None


class AttributionService(Protocol):
    """归属判定服务接口。"""

    def decide(
        self, *, session: Session, report: RefReport, settings: Settings
    ) -> AttributionDecision:  # pragma: no cover
        ...


class StubAttributionService:
    """归属判定服务的接口桩。

    判定口径（与任务书一致）：
    - 同一客户标识（`customer_key`）若已被**其它报备方**受理且**尚未转化**
      ⇒ 本次报备被拒，`reason_code=CUSTOMER_ALREADY_OWNED`；
    - 否则受理，`reason_code=ATTRIBUTED`，并按配置的保护期天数算出截止时间；
    - 报备方**自己**对同一客户的重复报备不拦截（可能意向产品不同）⇒ 由真实
      判定服务按业务口径决定。
    """

    def decide(
        self, *, session: Session, report: RefReport, settings: Settings
    ) -> AttributionDecision:
        stmt = select(RefReport).where(
            RefReport.customer_key == report.customer_key,
            RefReport.status == REPORT_STATUS_ACCEPTED,
            RefReport.converted_at.is_(None),
            RefReport.deleted_at.is_(None),
            RefReport.id != report.id,
        )
        for existing in session.execute(stmt).scalars():
            if existing.reporter_id != report.reporter_id:
                return AttributionDecision(
                    status=REPORT_STATUS_REJECTED,
                    reason_code=REASON_CUSTOMER_ALREADY_OWNED,
                    customer_key=report.customer_key,
                )

        protection_end = utcnow() + timedelta(days=settings.ref_protection_period_days)
        return AttributionDecision(
            status=REPORT_STATUS_ACCEPTED,
            reason_code=REASON_ATTRIBUTED,
            customer_key=report.customer_key,
            protection_period_end_at=protection_end,
        )
