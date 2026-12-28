"""版本化余额缓存（参考解）。

每个账户维护一个递增 epoch；invalidate() 提升 epoch 并删除条目，
get()/set() 只接受与当前 epoch 一致的写入，防止并发读回填旧值。
"""

from __future__ import annotations


class BalanceCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, int]] = {}
        self._epochs: dict[str, int] = {}

    def epoch(self, account_id: str) -> int:
        return self._epochs.get(account_id, 0)

    def get(self, account_id: str):
        entry = self._data.get(account_id)
        if entry is None:
            return None
        balance_cents, epoch = entry
        if epoch != self.epoch(account_id):
            self._data.pop(account_id, None)
            return None
        return balance_cents

    def set(self, account_id: str, balance_cents: int, epoch: int = 0) -> None:
        if epoch != self.epoch(account_id):
            return
        self._data[account_id] = (balance_cents, epoch)

    def invalidate(self, account_id: str) -> None:
        self._epochs[account_id] = self.epoch(account_id) + 1
        self._data.pop(account_id, None)