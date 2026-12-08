"""IAM 的**本地替身（接口桩）**：身份 → 角色 → 数据范围 + 对象可见性。

⚠️ **为什么这里是一份桩**（任务「依赖」栏：S2-IAM 身份、角色与数据范围，
   未合入时用接口桩或 mock 先行）：
   S2-IAM 工单还没合入 ⇒ ⇒ 本单**不能自己造一套真正的权限体系** ⇒ 这里用
   **与未来 IAM 同签名**的替身实现：
     - `resolve_principal(request, session) -> Principal`   （谁是调用者）
     - `resolve_scope(session, principal) -> ScopeContext`   （能看哪些对象/数据）
   S2-IAM 合入后，把环境变量 `APP_IAM_SCOPE_PROVIDER` 指向真实实现（或直接替换本
   模块的两个函数）⇒ ⇒ **聚合层与路由层一行都不用改**。

   替身复现了三件事（README 有对照表）：
     ① 组织 / 站点过滤：数据范围 = 员工的 org_id + site_id；
     ② sales 看不到 payments；
     ③ viewer 看得到对象、但**看不到金额**。

   ⚠️ **不许放宽权限**：角色→可见集合的映射是**白名单**（默认 deny），
     未知角色只能看到 company 本身，其余块全部隐藏。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.crm.enums import SECTION_ORDER
from app.iam.auth.tokens import TokenError, decode_access_token
from app.iam.models import Employee

# 入口权限码（任务书指定）
PERM_COMPANY_READ = "crm.company.read"

# 角色
ROLE_ADMIN = "admin"
ROLE_SALES = "sales"
ROLE_VIEWER = "viewer"

#: 全部对象（= 8 个响应块）
ALL_OBJECTS: frozenset[str] = frozenset(SECTION_ORDER)


@dataclass(frozen=True)
class Principal:
    """调用者身份（替身里 = employees 表的一行）。"""

    employee_id: str
    org_id: str
    site_id: str | None
    role: str
    display_name: str = ""


@dataclass(frozen=True)
class ScopeContext:
    """数据范围 + 对象可见性（聚合层只看这个对象，不看角色名）。"""

    org_id: str
    # site_ids 为 None 表示「本 org 下所有站点」；否则只有这些站点可见
    site_ids: tuple[str, ...] | None
    role: str
    readable_objects: frozenset[str]
    amount_visible: bool
    permissions: frozenset[str] = field(default_factory=lambda: frozenset({PERM_COMPANY_READ}))

    def can_read(self, obj: str) -> bool:
        return obj in self.readable_objects

    def can_read_amount(self, obj: str) -> bool:
        """能不能看**金额**字段（viewer 只能看对象、看不到金额）。"""
        return self.amount_visible and self.can_read(obj)

    def covers_site(self, site_id: str | None) -> bool:
        if self.site_ids is None:
            return True
        return site_id in self.site_ids


@dataclass(frozen=True)
class _RoleRule:
    readable_objects: frozenset[str]
    amount_visible: bool


#: 角色 → 可见规则（**白名单**，默认 deny）
ROLE_RULES: dict[str, _RoleRule] = {
    # 管理员：全部对象 + 金额
    ROLE_ADMIN: _RoleRule(readable_objects=ALL_OBJECTS, amount_visible=True),
    # 销售：看得见客户与商机，**看不见回款**（payments 整块隐藏）
    ROLE_SALES: _RoleRule(
        readable_objects=ALL_OBJECTS - {"payments"}, amount_visible=True
    ),
    # 观察者：对象可见，但**看不到金额**
    ROLE_VIEWER: _RoleRule(readable_objects=ALL_OBJECTS, amount_visible=False),
}

#: 未知角色 ⇒ 只看得到 company 本身（fail-closed）
_DEFAULT_RULE = _RoleRule(readable_objects=frozenset({"company"}), amount_visible=False)


def scope_for_role(role: str) -> ScopeContext:
    """按角色算出可见对象与金额可见性（纯函数，便于单测）。"""
    rule = ROLE_RULES.get((role or "").strip().lower(), _DEFAULT_RULE)
    return ScopeContext(
        org_id="",  # 由 resolve_scope 填
        site_ids=None,
        role=role,
        readable_objects=rule.readable_objects,
        amount_visible=rule.amount_visible,
    )


def resolve_principal(request: Request, session: Session) -> Principal:
    """从 Bearer 令牌里取调用者（IAM 替身）。

    ⚠️ **为什么放在接口函数里而不是做成 FastAPI 依赖**：查询预算要覆盖
       **IAM 的 SQL**（任务书口径：「路由进入到响应序列化期间的全部 SQL（含
       IAM）」）⇒ ⇒ 依赖里的 SQL 会跑到**别的线程**（FastAPI 的同步依赖走
       线程池）⇒ ⇒ 计数会漏 ⇒ ⇒ 身份解析与聚合在**同一个线程、同一个会话**
       里做，计数才准。
    """
    settings = request.app.state.settings
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthenticated", "message": "缺少访问令牌"},
        )
    try:
        payload = decode_access_token(token, settings.token_secret)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": str(exc)},
        ) from exc

    employee = session.get(Employee, payload.get("sub", ""))
    if employee is None or employee.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": "令牌主体不存在"},
        )
    if not employee.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "employee_not_active", "message": "员工账号不可用"},
        )
    return Principal(
        employee_id=employee.id,
        org_id=employee.org_id,
        site_id=employee.site_id,
        role=getattr(employee, "role", "") or "",
        display_name=employee.display_name,
    )


def resolve_scope(session: Session, principal: Principal) -> ScopeContext:
    """身份 → 数据范围 + 可见性（IAM 替身）。

    数据范围口径：
      - 组织：只能看**本 org** 的数据（跨 org ⇒ 404，不是 403）；
      - 站点：员工的 site_id 为空 ⇒ 本 org 全部站点；否则只有该站点。
    """
    base = scope_for_role(principal.role)
    site_ids = None if principal.site_id is None else (principal.site_id,)
    return ScopeContext(
        org_id=principal.org_id,
        site_ids=site_ids,
        role=principal.role,
        readable_objects=base.readable_objects,
        amount_visible=base.amount_visible,
        permissions=base.permissions,
    )
