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
    """跑「可读」的块，返回 {块名: 数据}（不可读的块不在这里）。

    ⚠️ **每块一个独立 Session**（任务书：同一个 Session 不可并发使用 ⇒ 每个块
       各自一个会话/连接）：**不管顺序还是并发**，每个块都从 `session_factory`
       开自己的 Session ⇒ 一次请求 = 1（IAM 身份）+ 1（企业）+ 7（其余块）
       = 9 条 SQL，每块一条聚合查询。
    """
    names = [
        name
        for name in SECTION_ORDER
        if name != "company" and scope.can_read(name)
    ]
    if not names:
        return {}

    if not parallel:
        # 顺序执行：每块各开一个独立 Session（各自的连接），一块一条 SQL。
        factory = session_factory or (lambda: session)
        results: dict[str, dict] = {}
        for name in names:
            with factory() as own_session:
                results[name] = _run_one(name, scope, company_id, settings, own_session)
        return results

    # ⚠️ **并发**：每块**必须用独立的会话**（同一个 Session 不可并发使用）⇒ ⇒
    #    这里给每块各开一个 Session（各自的连接）。查询计数器（ContextVar）只在
    #    请求线程里 set 过 ⇒ 必须在**主线程**先 copy_context() 把「带计数器的
    #    上下文」逐任务复制好，再交给 worker 执行（`ctx.run(_run)`）⇒ 子线程的
    #    SQL 仍然记在同一个请求头上。若在 worker 线程里 copy，复制的是 worker
    #    的空上下文 ⇒ 会**漏计**。
    if session_factory is None:
        raise RuntimeError("并发模式必须提供 session_factory（每块独立 Session）")
    contexts = {name: contextvars.copy_context() for name in names}

    def _task(name: str) -> tuple[str, dict]:
        def _run() -> tuple[str, dict]:
            with session_factory() as own_session:
                return name, _run_one(name, scope, company_id, settings, own_session)

        return contexts[name].run(_run)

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
