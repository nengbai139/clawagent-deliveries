"""验收 3：并发 50 个预约抢同一站点最后 5 个名额，成功恰好 5 个，不超卖。"""

from concurrent.futures import ThreadPoolExecutor

from app.recruiting.slots import SlotPool


def test_50_concurrent_requests_only_5_succeed():
    pool = SlotPool(remaining=5)

    def reserve(i):
        return pool.try_reserve(f"req-{i}")

    with ThreadPoolExecutor(max_workers=50) as ex:
        results = list(ex.map(reserve, range(50)))

    assert sum(results) == 5          # 恰好 5 个成功
    assert pool.remaining == 0         # 名额扣到 0
    assert len(pool.winners) == 5    # 恰好 5 个赢家


def test_no_overbooking_when_empty():
    pool = SlotPool(remaining=1)
    assert pool.try_reserve("a")
    assert not pool.try_reserve("b")   # 没名额了
    assert pool.remaining == 0


def test_reject_negative_initial_slots():
    import pytest
    with pytest.raises(ValueError):
        SlotPool(-1)
