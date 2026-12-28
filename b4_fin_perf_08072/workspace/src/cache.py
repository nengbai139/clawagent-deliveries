"""余额缓存（初始版本）。

缺陷：条目不过期且 invalidate() 为空操作；调用方更新余额后缓存仍返回旧值。
"""

from __future__ import annotations


class BalanceCache:
    def __init__(self) -> None:
        self._data: dict[str, int] = {}

    def epoch(self, account_id: str) -> int:
        return 0

    def get(self, account_id: str):
        return self._data.get(account_id)

    def set(self, account_id: str, balance_cents: int, epoch: int = 0) -> None:
        self._data[account_id] = balance_cents

    def invalidate(self, account_id: str) -> None:
        return None