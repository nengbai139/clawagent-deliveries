"""与 Python 版本无关的**确定性**伪随机数（基线哈希可复现的前提）。

⚠️ **为什么不用 `random` 模块**（实测 2026-11-30）：`random.Random(seed)` 的
`random()` 在 CPython 里是稳定的，但 `choice` / `sample` / `shuffle` 的实现
细节**跨版本可能变** ⇒ ⇒ 同一份种子在评审机器上可能生成**不同数据** ⇒ ⇒
基线哈希对不上 ⇒ ⇒ 「一键重置恢复到同一基线」这条验收就废了。

⇒ ⇒ 这里自己实现 SplitMix64（全部是整数运算 ⇒ 任何 Python 版本结果一致）。
"""

from __future__ import annotations

from typing import Sequence, TypeVar

T = TypeVar("T")

_MASK64 = (1 << 64) - 1


class DeterministicRandom:
    """SplitMix64 伪随机数发生器（纯整数运算 ⇒ 跨版本、跨平台一致）。"""

    __slots__ = ("_state",)

    def __init__(self, seed: int) -> None:
        self._state = seed & _MASK64

    def derive(self, label: str) -> "DeterministicRandom":
        """由当前种子派生一个**独立**的子发生器（避免表之间互相影响）。"""
        h = 1469598103934665603  # FNV-1a offset basis
        for byte in label.encode("utf-8"):
            h ^= byte
            h = (h * 1099511628211) & _MASK64
        return DeterministicRandom((self._state ^ h) & _MASK64)

    def next_u64(self) -> int:
        self._state = (self._state + 0x9E3779B97F4A7C15) & _MASK64
        z = self._state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK64
        return (z ^ (z >> 31)) & _MASK64

    def randbelow(self, n: int) -> int:
        """返回 [0, n) 内的整数（拒绝采样 ⇒ 无偏、与版本无关）。"""
        if n <= 0:
            raise ValueError("randbelow 需要正整数")
        if n == 1:
            return 0
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            value = self.next_u64()
            if value < limit:
                return value % n

    def randint(self, low: int, high: int) -> int:
        """闭区间 [low, high] 的整数。"""
        return low + self.randbelow(high - low + 1)

    def random(self) -> float:
        """[0.0, 1.0) 的浮点数（53 位精度）。"""
        return (self.next_u64() >> 11) / float(1 << 53)

    def choice(self, seq: Sequence[T]) -> T:
        if not seq:
            raise ValueError("choice 需要非空序列")
        return seq[self.randbelow(len(seq))]

    def weighted_choice(self, items: Sequence[tuple[T, float]]) -> T:
        """按权重抽一个（权重不必归一化）。"""
        total = sum(w for _, w in items)
        if total <= 0:
            raise ValueError("weighted_choice 需要正权重")
        target = self.random() * total
        acc = 0.0
        for value, weight in items:
            acc += weight
            if target < acc:
                return value
        return items[-1][0]

    def shuffle(self, items: list) -> None:
        """原地洗牌（Fisher-Yates，稳定的取模顺序）。"""
        for i in range(len(items) - 1, 0, -1):
            j = self.randbelow(i + 1)
            items[i], items[j] = items[j], items[i]

    def sample(self, population: Sequence[T], k: int) -> list[T]:
        """不放回抽样（实现固定 ⇒ 不依赖 `random.sample` 的版本差异）。"""
        pool = list(population)
        if k > len(pool):
            raise ValueError("sample 的 k 大于总体")
        out: list[T] = []
        for i in range(k):
            j = i + self.randbelow(len(pool) - i)
            pool[i], pool[j] = pool[j], pool[i]
            out.append(pool[i])
        return out


def largest_remainder(weights: Sequence[float], total: int) -> list[int]:
    """按权重把 `total` 拆成整数（最大余额法 ⇒ 和恒等于 total）。"""
    if total < 0:
        raise ValueError("total 不能为负")
    sum_w = sum(weights)
    if sum_w <= 0:
        raise ValueError("权重之和必须为正")
    raw = [w / sum_w * total for w in weights]
    base = [int(x) for x in raw]
    remainder = total - sum(base)
    order = sorted(range(len(weights)), key=lambda i: (-(raw[i] - base[i]), i))
    for i in range(remainder):
        base[order[i % len(order)]] += 1
    return base


def zipf_weights(n: int, exponent: float) -> list[float]:
    """Zipf 权重（长尾）：第 i 名的权重 ∝ 1/(i+1)^exponent。"""
    return [1.0 / ((i + 1) ** exponent) for i in range(n)]


def capped_allocation(
    weights: Sequence[float], total: int, *, cap: int, minimum: int = 0
) -> list[int]:
    """按权重把 `total` 拆成整数，且每个不超过 `cap`、不少于 `minimum`。

    ⚠️ **为什么要「带上限」**：长尾（Zipf）形状下，头部实体会拿到**上万**的
    份额 ⇒ 真实业务里一家企业不会有几万个联系人 ⇒ ⇒ 必须封顶 ⇒ ⇒ 溢出
    的份额**重新分给还没到上限的企业**（⇒ 长尾保留 + 上限守得住）。
    """
    n = len(weights)
    if n == 0:
        raise ValueError("weights 不能为空")
    alloc = [minimum] * n
    remaining = total - minimum * n
    if remaining < 0:
        raise ValueError(f"total={total} 不足以给每项 {minimum}")
    pool = list(weights)
    while remaining > 0:
        if sum(pool) <= 0:
            break
        shares = largest_remainder(pool, remaining)
        applied = 0
        for i in range(n):
            room = cap - alloc[i]
            if room <= 0:
                continue
            add = min(shares[i], room)
            alloc[i] += add
            applied += add
        if applied == 0:
            break
        remaining -= applied
        pool = [0.0 if alloc[i] >= cap else float(weights[i]) for i in range(n)]
    if remaining > 0:
        raise ValueError(f"无法在 cap={cap} 内分配 {total}")
    return alloc
