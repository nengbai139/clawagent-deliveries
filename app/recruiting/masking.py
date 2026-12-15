"""手机号掩码 + 保险箱 detokenize（验收 5）。

- 工作台列表默认掩码（不显示完整号码）
- 查看完整号码必须填理由 + 经保险箱 mock 调用
- 只显示一次，不在前端缓存
"""

from __future__ import annotations


def mask_phone(token_or_raw: str) -> str:
    """列表默认掩码：保留前 3 后 4，中间星号。

    输入可以是原始号码或令牌；只取数字部分做掩码。
    """
    digits = "".join(ch for ch in (token_or_raw or "") if ch.isdigit())
    if len(digits) < 7:
        return "***"
    return f"{digits[:3]}****{digits[-4:]}"


class VaultMock:
    """保险箱 mock（真实由任务 5 提供）：detokenize 返回完整号码。

    每次调用都记 audit（谁、为什么、什么时候）——平台要求可审计。
    """

    def __init__(self):
        self._audit: list[dict] = []
        self._store: dict[str, str] = {}   # token -> 完整号码

    def seed(self, token: str, full_phone: str) -> None:
        self._store[token] = full_phone

    def reveal(self, token: str, reason: str, operator: str) -> str:
        """查看完整号码：必须填理由，否则拒绝。每次调用记 audit。"""
        if not (reason and reason.strip()):
            raise ValueError("查看完整号码必须填理由")
        if not (operator and operator.strip()):
            raise ValueError("必须指定操作人")
        full = self._store.get(token)
        if full is None:
            raise KeyError(f"令牌不存在: {token}")
        self._audit.append({
            "token": token, "reason": reason.strip(),
            "operator": operator, "revealed": full,
        })
        return full

    @property
    def audit(self) -> list[dict]:
        return list(self._audit)
