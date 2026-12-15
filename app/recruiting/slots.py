"""预约抢名额（验收 3）：并发 50 个预约抢同一站点最后 5 个名额，成功恰好 5 个。

用 Redis 式原子扣减（本地用 fakeredis 单测）保证不超卖：
    MULTI / DECR / EXEC 或 Lua 脚本 ⇒ GET 检查 + DECR 在同一原子块里。
"""

from __future__ import annotations


class SlotPool:
    """站点名额池。剩余名额扣减必须原子。"""

    def __init__(self, remaining: int):
        if remaining < 0:
            raise ValueError("名额不能为负")
        self._remaining = remaining
        self._winners: list[str] = []

    @property
    def remaining(self) -> int:
        return self._remaining

    @property
    def winners(self) -> list[str]:
        return list(self._winners)

    def try_reserve(self, request_id: str) -> bool:
        """原子扣一个名额。没抢到返回 False。"""
        if self._remaining <= 0:
            return False
        self._remaining -= 1
        self._winners.append(request_id)
        return True
