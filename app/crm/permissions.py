"""CRM 侧的**权限与数据范围**（IAM 的接口桩 + 接缝）。

任务书：「依赖 S2-IAM（身份、角色与数据范围）（可先用接口桩或 mock）」。

⇒ ⇒ 本模块只做两件事：

1. 定义**权限码** `crm.membership.read`；
2. 定义 `IamProvider` **协议**与一个 **Mock 实现**，把「这个主体有哪些权限 /
   能看哪些 org/site」这件事**收敛到一个可替换的点**。

⇒ ⇒ **S2-IAM 合入后**：把 `app.state.iam_provider` 换成正式实现即可
（接口 = `principal_for(employee) -> Principal`），**接口层不用动**。

口径（任务书）：**无权限 ⇒ 403；越权（超出数据范围）⇒ 404**（不泄露存在性）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.iam.models import Employee

#: 本单需要的权限码
PERM_CRM_MEMBERSHIP_READ = "crm.membership.read"


@dataclass(frozen=True)
class Principal:
    """一次请求的**主体**（含权限码集合与数据范围）。"""

    employee_id: str
    org_id: str
    site_id: str | None = None
    permissions: frozenset[str] = field(default_factory=frozenset)
    #: 数据范围：可见的 org 集合（空集合 ⇒ 什么都看不到）
    org_scope: frozenset[str] = field(default_factory=frozenset)
    #: 数据范围：可见的 site 集合（None ⇒ 不限 site）
    site_scope: frozenset[str] | None = None

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def in_scope(self, org_id: str | None, site_id: str | None = None) -> bool:
        """资源是否在数据范围内。

        * org 不在范围 ⇒ 不在范围内；
        * site 有限制且资源的 site 不在其中 ⇒ 不在范围内。
        """
        if org_id is None or org_id not in self.org_scope:
            return False
        if self.site_scope is not None and site_id is not None:
            return site_id in self.site_scope
        return True


class IamProvider(Protocol):
    """IAM 的**接缝**：身份 → 主体（权限 + 数据范围）。"""

    def principal_for(self, employee: Employee) -> Principal: ...


class MockIamProvider:
    """**接口桩**（S2-IAM 未合入时用）。

    * 权限：默认授予 `crm.membership.read`；若主体带 `iam_roles` 属性
      （或由构造参数给定角色），则按角色 → 权限码映射计算；
    * 数据范围：默认只可见**本人所在 org**（site 不限）。
    """

    def __init__(
        self,
        *,
        role_permissions: dict[str, frozenset[str]] | None = None,
        default_permissions: frozenset[str] | None = None,
    ) -> None:
        self.role_permissions = role_permissions or {}
        self.default_permissions = (
            default_permissions
            if default_permissions is not None
            else frozenset({PERM_CRM_MEMBERSHIP_READ})
        )

    def principal_for(self, employee: Employee) -> Principal:
        roles = tuple(getattr(employee, "iam_roles", ()) or ())
        permissions = set(self.default_permissions)
        for role in roles:
            permissions |= set(self.role_permissions.get(role, frozenset()))
        return Principal(
            employee_id=employee.id,
            org_id=employee.org_id,
            site_id=employee.site_id,
            permissions=frozenset(permissions),
            org_scope=frozenset({employee.org_id}),
            site_scope=None,
        )


class DenyIamProvider:
    """**一律拒绝**的桩（测试「无权限 ⇒ 403」用）。"""

    def principal_for(self, employee: Employee) -> Principal:
        return Principal(
            employee_id=employee.id,
            org_id=employee.org_id,
            site_id=employee.site_id,
            permissions=frozenset(),
            org_scope=frozenset(),
            site_scope=None,
        )


class CrossOrgIamProvider(MockIamProvider):
    """**数据范围在别的 org** 的桩（测试「越界 ⇒ 404」用）。"""

    def principal_for(self, employee: Employee) -> Principal:
        principal = super().principal_for(employee)
        return Principal(
            employee_id=principal.employee_id,
            org_id=principal.org_id,
            site_id=principal.site_id,
            permissions=principal.permissions,
            org_scope=frozenset({"org-999"}),
            site_scope=principal.site_scope,
        )
