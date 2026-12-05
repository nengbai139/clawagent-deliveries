"""报备域的业务逻辑（接口层只做参数校验与错误映射）。

口径速览（详见 `docs/orders/2913.md`）：
- **每天最多 20 单**：按「报备方 + 报备日」计数（报备日按 UTC+8 切分）⇒ 第 21 单 429；
- **数据范围**：报备方只看得到自己的报备 ⇒ 访问他人报备一律 404（不泄露存在性）；
- **撤回**：`submitted` 或 `accepted` 且未转化 ⇒ 可撤回；撤回后**释放客户标识**
  （别的报备方就能对同一企业报备并被受理）；`converted` / `rejected` / `withdrawn` ⇒ 409；
- **受理后不可改**：受理（以及之后的状态）不允许改客户信息 ⇒ 只能撤回后重新提交
  （重新提交 ⇒ 新的报备时间，保护期重新算）；
- **规则版本**：报备方已同意的规则版本 ≠ 平台当前版本 ⇒ 409 `RULE_REACCEPT_REQUIRED`。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ref.attribution import AttributionDecision, AttributionService
from app.ref.identity import ReporterIdentity
from app.ref.models import (
    EVENT_ACCEPTED,
    EVENT_CONVERTED,
    EVENT_PROTECTION_PERIOD_ENDED,
    EVENT_REJECTED,
    EVENT_REWARD_CHANGED,
    EVENT_SUBMITTED,
    EVENT_UPDATED,
    EVENT_WITHDRAWN,
    REWARD_STATUS_NONE,
    REPORT_STATUS_ACCEPTED,
    REPORT_STATUS_CONVERTED,
    REPORT_STATUS_REJECTED,
    REPORT_STATUS_SUBMITTED,
    REPORT_STATUS_WITHDRAWN,
    RefReport,
    RefReportEvent,
    RefReporter,
    utcnow,
)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class RefError(Exception):
    """业务错误 ⇒ 接口层转成机器可读的 JSON 错误体。"""

    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------


def mask_mobile(mobile: str | None) -> str | None:
    """手机号脱敏：138****5678（前 3 位 + 后 4 位，中间掩码）。

    ⚠️ **列表接口必须走这里**（验收标准第 4 条）：报备方列表里不能出现完整手机号。

    ⚠️ **位数不对 ⇒ 整串打码**（订单 #2913 交付前安全复核）：
        旧写法对 8~10 位的畸形号码会显示「前 3 + 后 4」⇒ ⇒ 7 位几乎等于
        明文 ⇒ ⇒ 泄漏。⇒ 现在：**只有规范的 11 位**才做首尾保留，
        其余一律整串打码（且不泄露长度以外的信息）。
    """
    if mobile is None:
        return None
    digits = re.sub(r"\D", "", mobile)
    if not digits:
        return "****"
    if len(digits) != 11:
        return "*" * len(digits)
    return f"{digits[:3]}****{digits[-4:]}"


def build_customer_key(customer_name: str, customer_uscc: str | None) -> str:
    """客户标识：统一社会信用代码优先，否则用规范化后的企业名。

    「撤回后释放客户标识」说的就是这个键 ⇒ 归属判定与占用都用它。
    """
    uscc = re.sub(r"[^0-9A-Za-z]", "", customer_uscc or "").upper()
    if uscc:
        return f"uscc:{uscc}"
    name = re.sub(r"\s+", "", customer_name or "").strip()
    return f"name:{name}"


def day_start(now: datetime, offset_hours: int) -> datetime:
    """报备日的起点（按 `offset_hours` 的**本地墙上时间**切日；默认 UTC+8 ⇒ 北京时间零点）。

    ⚠️⚠️ **不能拿「UTC 零点再减 offset」**（订单 #2913 复核返工点）：

        原来写的是 ``now.replace(hour=0, ...) - timedelta(hours=offset_hours)``
        ⇒ ⇒ 那是「**当前 UTC 日期**对应的本地零点」⇒ ⇒ 在 UTC 16:00–24:00
        （**北京时间次日 00:00–08:00**）之间，UTC 日期还停在前一天 ⇒ ⇒ 起点
        算成了**前一天**的本地零点 ⇒ ⇒ 前一天的报备被算进今天 ⇒ ⇒ 报备方
        在北京时间 00:00–08:00 之间会被误判成「今天已经 20 单」⇒ ⇒ **被
        误拦（429）**。

        例：某报备方北京时间 12-01 提交了 20 单；12-02 00:30 提交当天第 1 单
        ⇒ ⇒ 被返回 429，要到 08:00 之后才恢复。

    ⇒ ⇒ 现在：**先把时刻换算到本地墙上时间 → 取本地零点 → 再换算回 UTC**
    ⇒ ⇒ 这样不管当前时刻落在本地哪一天，算出来的都是**那一天**的零点。
    """
    local_now = now + timedelta(hours=offset_hours)
    local_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return local_start - timedelta(hours=offset_hours)


def lock_reporter(session: Session, reporter_id: str) -> None:
    """锁住这一行报备方，直到本次提交提交事务。

    不锁的话，两个并发请求会同时数到 19，然后都插入，一天就会超过 20 单。
    锁的是这一行，别的报备方不受影响。
    """
    session.execute(
        select(RefReporter.id).where(RefReporter.id == reporter_id).with_for_update()
    )


def count_submitted_today(
    session: Session, *, reporter_id: str, now: datetime, settings: Settings
) -> int:
    """今天（报备日）已提交的单数。"""
    stmt = (
        select(func.count())
        .select_from(RefReport)
        .where(
            RefReport.reporter_id == reporter_id,
            RefReport.submitted_at >= day_start(now, settings.ref_day_start_offset_hours),
            RefReport.deleted_at.is_(None),
        )
    )
    return int(session.execute(stmt).scalar_one())


def get_or_create_reporter(
    session: Session, *, identity: ReporterIdentity, settings: Settings
) -> RefReporter:
    """按 IAM 主体取报备方；第一次出现 ⇒ 建档（建档即视为已同意当前规则版本）。"""
    stmt = select(RefReporter).where(RefReporter.iam_subject == identity.iam_subject)
    row = session.execute(stmt).scalar_one_or_none()
    if row is not None:
        return row

    row = RefReporter(
        org_id=identity.org_id,
        site_id=identity.site_id,
        iam_subject=identity.iam_subject,
        reporter_type=identity.reporter_type,
        display_name=identity.display_name,
        # ⚠️ **建档即已同意**当前规则版本（线下签约/入驻时已确认）⇒ 之后平台升级
        #    规则版本时，老报备方才会被要求重新同意（409 RULE_REACCEPT_REQUIRED）。
        agreed_rules_version=settings.ref_rules_version,
        created_by=identity.iam_subject,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def ensure_rules_accepted(
    reporter: RefReporter, *, settings: Settings, client_rules_version: str | None = None
) -> None:
    """规则版本一致性校验 ⇒ 不一致就 409 `RULE_REACCEPT_REQUIRED`。"""
    current = settings.ref_rules_version
    if reporter.agreed_rules_version != current:
        raise RefError(
            "RULE_REACCEPT_REQUIRED",
            f"报备规则已更新到 {current}，请重新同意规则版本后再提交",
            409,
        )
    if client_rules_version and client_rules_version != current:
        raise RefError(
            "RULE_REACCEPT_REQUIRED",
            f"报备规则已更新到 {current}，请重新同意规则版本后再提交",
            409,
        )


def record_event(
    session: Session,
    *,
    report: RefReport,
    event_type: str,
    from_status: str | None = None,
    to_status: str | None = None,
    occurred_at: datetime | None = None,
    detail: dict | None = None,
) -> RefReportEvent:
    event = RefReportEvent(
        org_id=report.org_id,
        site_id=report.site_id,
        report_id=report.id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        occurred_at=occurred_at or utcnow(),
        detail=json.dumps(detail or {}, ensure_ascii=False),
        created_by=report.created_by,
    )
    session.add(event)
    return event


# ---------------------------------------------------------------------------
# 写操作
# ---------------------------------------------------------------------------


def submit_report(
    session: Session,
    *,
    reporter: RefReporter,
    settings: Settings,
    attribution: AttributionService,
    customer_name: str,
    customer_uscc: str | None,
    contact_name: str,
    contact_mobile: str,
    intended_product: str,
    remark: str | None,
    client_rules_version: str | None = None,
) -> RefReport:
    """提交报备 ⇒ 同步调用归属判定 ⇒ 返回报备（含 status 与 reason_code）。"""
    now = utcnow()

    # ① 规则版本（不一致 ⇒ 409）
    ensure_rules_accepted(
        reporter, settings=settings, client_rules_version=client_rules_version
    )

    # ② 每日限流（第 21 单 ⇒ 429）。先锁报备方这一行，再计数。
    lock_reporter(session, reporter.id)
    used = count_submitted_today(
        session, reporter_id=reporter.id, now=now, settings=settings
    )
    if used >= settings.ref_daily_report_limit:
        raise RefError(
            "DAILY_LIMIT_EXCEEDED",
            f"每个报备方每天最多提交 {settings.ref_daily_report_limit} 单报备，"
            f"今天已提交 {used} 单",
            429,
        )

    report = RefReport(
        org_id=reporter.org_id,
        site_id=reporter.site_id,
        reporter_id=reporter.id,
        customer_name=customer_name.strip(),
        customer_uscc=(customer_uscc or "").strip() or None,
        customer_key=build_customer_key(customer_name, customer_uscc),
        contact_name=contact_name.strip(),
        contact_mobile=contact_mobile.strip(),
        intended_product=intended_product.strip(),
        remark=(remark or "").strip() or None,
        status=REPORT_STATUS_SUBMITTED,
        reason_code=None,
        rules_version=settings.ref_rules_version,
        reward_status=REWARD_STATUS_NONE,
        submitted_at=now,
        created_by=reporter.iam_subject,
    )
    session.add(report)
    session.flush()
    record_event(
        session,
        report=report,
        event_type=EVENT_SUBMITTED,
        from_status=None,
        to_status=REPORT_STATUS_SUBMITTED,
        occurred_at=now,
        detail={"customer_key": report.customer_key},
    )

    # ③ 同步调用归属判定服务
    decision: AttributionDecision = attribution.decide(
        session=session, report=report, settings=settings
    )
    report.status = decision.status
    report.reason_code = decision.reason_code
    report.customer_key = decision.customer_key
    if decision.status == REPORT_STATUS_ACCEPTED:
        report.protection_period_end_at = decision.protection_period_end_at
        record_event(
            session,
            report=report,
            event_type=EVENT_ACCEPTED,
            from_status=REPORT_STATUS_SUBMITTED,
            to_status=REPORT_STATUS_ACCEPTED,
            occurred_at=now,
            detail={
                "reason_code": decision.reason_code,
                "protection_period_end_at": _iso(
                    decision.protection_period_end_at
                ),
            },
        )
    elif decision.status == REPORT_STATUS_REJECTED:
        record_event(
            session,
            report=report,
            event_type=EVENT_REJECTED,
            from_status=REPORT_STATUS_SUBMITTED,
            to_status=REPORT_STATUS_REJECTED,
            occurred_at=now,
            detail={"reason_code": decision.reason_code},
        )

    session.commit()
    session.refresh(report)
    return report


def update_report(
    session: Session,
    *,
    reporter: RefReporter,
    settings: Settings,
    attribution: AttributionService,
    report_id: str,
    customer_name: str | None = None,
    customer_uscc: str | None = None,
    contact_name: str | None = None,
    contact_mobile: str | None = None,
    intended_product: str | None = None,
    remark: str | None = None,
) -> RefReport:
    """改客户信息 —— **仅 `submitted` 状态允许**。

    ⚠️ **受理（accepted）之后不允许修改**：客户信息一旦受理就不能再改 ⇒
    只能撤回后重新提交（重新提交按新的报备时间判定）。
    """
    report = _get_own_report(session, reporter=reporter, report_id=report_id)
    if report.status != REPORT_STATUS_SUBMITTED:
        raise RefError(
            "REPORT_IMMUTABLE_AFTER_ACCEPTED",
            "报备已受理，不能再修改客户信息；如需变更请先撤回再重新提交",
            409,
        )

    if customer_name is not None:
        report.customer_name = customer_name.strip()
    if customer_uscc is not None:
        report.customer_uscc = customer_uscc.strip() or None
    if contact_name is not None:
        report.contact_name = contact_name.strip()
    if contact_mobile is not None:
        report.contact_mobile = contact_mobile.strip()
    if intended_product is not None:
        report.intended_product = intended_product.strip()
    if remark is not None:
        report.remark = remark.strip() or None

    report.customer_key = build_customer_key(report.customer_name, report.customer_uscc)
    record_event(
        session,
        report=report,
        event_type=EVENT_UPDATED,
        from_status=report.status,
        to_status=report.status,
        detail={"customer_key": report.customer_key},
    )

    # 客户标识变了 ⇒ 重新判定归属
    decision = attribution.decide(session=session, report=report, settings=settings)
    report.status = decision.status
    report.reason_code = decision.reason_code
    if decision.status == REPORT_STATUS_ACCEPTED:
        report.protection_period_end_at = decision.protection_period_end_at
        record_event(
            session,
            report=report,
            event_type=EVENT_ACCEPTED,
            from_status=REPORT_STATUS_SUBMITTED,
            to_status=REPORT_STATUS_ACCEPTED,
            detail={"reason_code": decision.reason_code},
        )
    elif decision.status == REPORT_STATUS_REJECTED:
        record_event(
            session,
            report=report,
            event_type=EVENT_REJECTED,
            from_status=REPORT_STATUS_SUBMITTED,
            to_status=REPORT_STATUS_REJECTED,
            detail={"reason_code": decision.reason_code},
        )

    session.commit()
    session.refresh(report)
    return report


def withdraw_report(
    session: Session, *, reporter: RefReporter, report_id: str
) -> RefReport:
    """撤回报备 ⇒ 释放客户标识。

    可撤回：`submitted`、`accepted` 且**未转化**。
    不可撤回：`converted`（已转化）、`rejected`、`withdrawn` ⇒ 409。
    """
    report = _get_own_report(session, reporter=reporter, report_id=report_id)

    if report.status == REPORT_STATUS_WITHDRAWN:
        raise RefError("REPORT_NOT_WITHDRAWABLE", "报备已撤回", 409)
    if report.status == REPORT_STATUS_CONVERTED:
        raise RefError("REPORT_NOT_WITHDRAWABLE", "报备已转化，不能撤回", 409)
    if report.status == REPORT_STATUS_REJECTED:
        raise RefError("REPORT_NOT_WITHDRAWABLE", "报备未受理，不能撤回", 409)
    if report.status == REPORT_STATUS_ACCEPTED and report.converted_at is not None:
        raise RefError("REPORT_NOT_WITHDRAWABLE", "报备已转化，不能撤回", 409)
    if report.status not in (REPORT_STATUS_SUBMITTED, REPORT_STATUS_ACCEPTED):
        raise RefError("REPORT_NOT_WITHDRAWABLE", "当前状态不能撤回", 409)

    now = utcnow()
    from_status = report.status
    report.status = REPORT_STATUS_WITHDRAWN
    report.withdrawn_at = now
    record_event(
        session,
        report=report,
        event_type=EVENT_WITHDRAWN,
        from_status=from_status,
        to_status=REPORT_STATUS_WITHDRAWN,
        occurred_at=now,
        # 撤回 ⇒ 客户标识被释放（别的报备方可以再报同一企业）
        detail={"released_customer_key": report.customer_key},
    )
    session.commit()
    session.refresh(report)
    return report


# ---------------------------------------------------------------------------
# 读操作
# ---------------------------------------------------------------------------


def _get_own_report(
    session: Session, *, reporter: RefReporter, report_id: str
) -> RefReport:
    """取**自己**的报备；不是自己的 ⇒ 404（不泄露「存在但不属于你」）。"""
    report = session.get(RefReport, report_id)
    if (
        report is None
        or report.deleted_at is not None
        or report.reporter_id != reporter.id
    ):
        raise RefError("REPORT_NOT_FOUND", "报备不存在", 404)
    return report


def list_reports(
    session: Session,
    *,
    reporter: RefReporter,
    status: str | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[RefReport], int, int]:
    """本人的报备列表（分页）。返回 (行, 总条数, 每页条数)。"""
    page = max(1, int(page))
    page_size = min(MAX_PAGE_SIZE, max(1, int(page_size)))

    conditions = [
        RefReport.reporter_id == reporter.id,
        RefReport.deleted_at.is_(None),
    ]
    if status:
        conditions.append(RefReport.status == status)

    total = int(
        session.execute(
            select(func.count()).select_from(RefReport).where(*conditions)
        ).scalar_one()
    )
    rows = list(
        session.execute(
            select(RefReport)
            .where(*conditions)
            .order_by(RefReport.submitted_at.desc(), RefReport.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars()
    )
    return rows, total, page_size


def get_report_detail(
    session: Session, *, reporter: RefReporter, report_id: str
) -> RefReport:
    return _get_own_report(session, reporter=reporter, report_id=report_id)


def list_events(session: Session, *, report_id: str) -> list[RefReportEvent]:
    stmt = (
        select(RefReportEvent)
        .where(RefReportEvent.report_id == report_id, RefReportEvent.deleted_at.is_(None))
        .order_by(RefReportEvent.occurred_at.asc(), RefReportEvent.id.asc())
    )
    return list(session.execute(stmt).scalars())


# ---------------------------------------------------------------------------
# 序列化
# ---------------------------------------------------------------------------


def _iso(value: datetime | None) -> str | None:
    """时间 ⇒ UTC ISO 字符串（统一带 `Z`）。

    ⚠️ **为什么这么转**：SQLite 读回来的 DATETIME **不带时区**（值本身就是
       UTC 墙上时间），PostgreSQL 读回来是 aware ⇒ ⇒ 统一成 UTC + `Z`，
       客户端不用猜时区。
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _as_utc_naive(value: datetime) -> datetime:
    """把时间统一成「naive UTC」⇒ 拿来比较（SQLite 读回来是 naive，PostgreSQL 是 aware）。"""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


# 时间线排序用的固定顺序（同一时刻发生的事件按业务先后排）
_EVENT_ORDER = {
    EVENT_SUBMITTED: 0,
    EVENT_UPDATED: 1,
    EVENT_ACCEPTED: 2,
    EVENT_REJECTED: 3,
    EVENT_WITHDRAWN: 4,
    EVENT_CONVERTED: 5,
    EVENT_PROTECTION_PERIOD_ENDED: 6,
    EVENT_REWARD_CHANGED: 7,
}


def _timeline_sort_key(item: dict) -> tuple:
    """按「发生时间 → 业务顺序」排；没有发生时间的（当前奖励状态）排最后。"""
    occurred_at = item.get("occurred_at")
    return (
        occurred_at is None,
        occurred_at or "",
        _EVENT_ORDER.get(item.get("type"), 99),
    )


def build_timeline(report: RefReport, events: list[RefReportEvent]) -> list[dict]:
    """状态时间线：提交、受理、保护期截止、转化、奖励状态、撤回。"""
    from app.ref.models import EVENT_LABELS, EVENT_REWARD_CHANGED

    now = utcnow()
    items: list[dict] = []
    for event in events:
        items.append(
            {
                "type": event.event_type,
                "label": EVENT_LABELS.get(event.event_type, event.event_type),
                "occurred_at": _iso(event.occurred_at),
                "state": "actual",
                "from_status": event.from_status,
                "to_status": event.to_status,
                "detail": json.loads(event.detail) if event.detail else {},
            }
        )

    # 保护期截止：受理成功才有（还没到 ⇒ state=scheduled）
    if report.protection_period_end_at:
        items.append(
            {
                "type": EVENT_PROTECTION_PERIOD_ENDED,
                "label": EVENT_LABELS[EVENT_PROTECTION_PERIOD_ENDED],
                "occurred_at": _iso(report.protection_period_end_at),
                "state": (
                    "reached"
                    if _as_utc_naive(report.protection_period_end_at)
                    <= _as_utc_naive(now)
                    else "scheduled"
                ),
                "from_status": None,
                "to_status": None,
                "detail": {},
            }
        )

    # 奖励状态（由结算侧回写，这里只展示当前值）
    items.append(
        {
            "type": EVENT_REWARD_CHANGED,
            "label": EVENT_LABELS[EVENT_REWARD_CHANGED],
            "occurred_at": None,
            "state": "actual",
            "from_status": None,
            "to_status": None,
            "detail": {"reward_status": report.reward_status},
        }
    )

    items.sort(key=_timeline_sort_key)
    return items


def serialize_report(
    report: RefReport, *, timeline: list[dict] | None = None, mask: bool = True
) -> dict:
    """报备的对外表示。

    ⚠️ `mask=True` ⇒ 联系人手机号脱敏（**列表接口必须脱敏**，验收标准第 4 条）；
       `mask=False` ⇒ 明文（**只有本人看自己那条详情时**才给明文）。
    """
    mobile = report.contact_mobile
    data = {
        "id": report.id,
        "status": report.status,
        "reason_code": report.reason_code,
        "customer": {
            "name": report.customer_name,
            "uscc": report.customer_uscc,
            "customer_key": report.customer_key,
        },
        "contact": {
            "name": report.contact_name,
            "mobile": mask_mobile(mobile) if mask else mobile,
            "mobile_masked": bool(mask),
        },
        "intended_product": report.intended_product,
        "remark": report.remark,
        "rules_version": report.rules_version,
        "submitted_at": _iso(report.submitted_at),
        "protection_period_end_at": _iso(report.protection_period_end_at),
        "converted_at": _iso(report.converted_at),
        "withdrawn_at": _iso(report.withdrawn_at),
        "reward_status": report.reward_status,
    }
    if timeline is not None:
        data["timeline"] = timeline
    return data
