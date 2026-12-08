"""概览的编排层：跑八个聚合 → 按权限投影成响应。

职责边界：
  - **聚合层**（app/crm/aggregates.py）：每块一条 SQL，口径固定；
  - **编排层**（本文件）：决定「哪些块要跑」「哪些字段要抹掉」；
  - **路由层**（app/api/crm/companies.py）：鉴权、计数、404/403、响应。
"""

from __future__ import annotations

import contextvars
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from sqlalchemy.orm import Session

from app.crm.aggregates import SECTION_AGGREGATORS
from app.crm.enums import SECTION_ORDER
from app.crm.scopes import ScopeContext
from app.core.config import Settings


class CompanyNotFound(Exception):
    """企业不在调用者的 org / site 范围内（⇒ 路由层转 404）。"""


#: 各块里的**金额字段**（调用者没有金额权限时 ⇒ 整个字段不出现）
AMOUNT_FIELDS: dict[str, tuple[str, ...]] = {
    "opportunities": ("open_expected_first_year_amount_fen",),
    "contracts": ("active_amount_fen",),
    "payments": ("outstanding_total_fen",),
}

#: 嵌套在子对象里的金额字段
NESTED_AMOUNT_FIELDS: dict[str, tuple[tuple[str, str], ...]] = {
    "opportunities": (("latest_won", "expected_first_year_amount_fen"),),
}


def project_section(name: str, data: dict, scope: ScopeContext) -> dict:
    """按可见性投影一个块：没权限的**金额字段整个省略**（不是 null）。"""
    out = dict(data)
    if not scope.can_read_amount(name):
        for field in AMOUNT_FIELDS.get(name, ()):
            out.pop(field, None)
        for parent, field in NESTED_AMOUNT_FIELDS.get(name, ()):
            child = out.get(parent)
            if isinstance(child, dict):
                child = dict(child)
                child.pop(field, None)
                out[parent] = child
    return out


def _run_one(
    name: str,
    scope: ScopeContext,
    company_id: str,
    settings: Settings,
    session: Session,
) -> dict:
    return SECTION_AGGREGATORS[name](session, scope, company_id, settings)


def collect_sections(
    session: Session,
    scope: ScopeContext,
    company_id: str,
    settings: Settings,
    *,
    session_factory: Callable[[], Session] | None = None,
    parallel: bool = False,
) -> dict[str, dict]:
    """跑「可读」的块，返回 {块名: 数据}（不可读的块不在这里）。"""
    names = [
        name
        for name in SECTION_ORDER
        if name != "company" and scope.can_read(name)
    ]
    if not names:
        return {}

    if not parallel or session_factory is None:
        # 顺序执行：一条会话 ⇒ 一次连接 ⇒ 8 条语句
        return {name: _run_one(name, scope, company_id, settings, session) for name in names}

    # ⚠️ **并发**：每块**必须用独立的会话**（同一个 Session 不可并发使用）⇒ ⇒
    #    这里给每块各开一个 Session（各自的连接）；再用 copy_context() 把
    #    **同一个查询计数器**带进子线程（否则子线程的 SQL 统计不到）。
    #
    #    ⚠️ **每个线程要 copy 一次 context**：同一个 Context 对象**不能**被
    #    多个线程同时 enter（会报 "cannot enter context"）⇒ ⇒ 逐线程复制。
    def _task(name: str) -> tuple[str, dict]:
        def _run() -> tuple[str, dict]:
            with session_factory() as own_session:
                return name, _run_one(name, scope, company_id, settings, own_session)

        return contextvars.copy_context().run(_run)

    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        for name, data in pool.map(_task, names):
            results[name] = data
    return results


def build_overview(
    session: Session,
    scope: ScopeContext,
    company_id: str,
    settings: Settings,
    *,
    session_factory: Callable[[], Session] | None = None,
    parallel: bool = False,
) -> dict:
    """组装完整响应（含 hidden_sections）。企业不可见 ⇒ 抛 CompanyNotFound。"""
    from app.crm.aggregates import company_summary

    company = company_summary(session, scope, company_id, settings)
    if company is None:
        raise CompanyNotFound(company_id)

    visible = collect_sections(
        session,
        scope,
        company_id,
        settings,
        session_factory=session_factory,
        parallel=parallel,
    )

    payload: dict = {"company": company}
    hidden: list[str] = []
    for name in SECTION_ORDER:
        if name == "company":
            continue
        if name not in visible:
            payload[name] = None
            hidden.append(name)
            continue
        payload[name] = project_section(name, visible[name], scope)
    payload["hidden_sections"] = hidden
    return payload
