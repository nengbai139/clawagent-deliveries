"""S2-IAM 接口桩。

本单依赖 S2-IAM 提供当前用户、org_id 与数据范围。真实 IAM 未合入前，用本模块
的 `MockIam` 占位：

- `org_id`：**不接客户端传参**，由 `MockIam` 提供（测试 / 本地用固定值）；
- `owner_user_id=me`：解析为 `MockIam.current_identity().user_id`。

接入真实 S2-IAM 时，把 `app/main.py` 里注入的 `MockIam` 换成实现同一协议的
适配器即可（见 docs/orders/2844.md 的对接点）。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CrmIdentity:
    org_id: str
    user_id: str | None = None


class MockIam:
    """本地 / 测试用的 IAM 替身。"""

    def __init__(self, org_id: str = "org-001", user_id: str | None = "user-001"):
        self._org_id = org_id
        self._user_id = user_id

    def current_identity(self) -> CrmIdentity:
        return CrmIdentity(org_id=self._org_id, user_id=self._user_id)
