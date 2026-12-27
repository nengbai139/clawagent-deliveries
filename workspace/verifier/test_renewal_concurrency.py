"""并发正确性与时延：同会员 10 并发不丢更新；同 expectedVersion 只有 1 个成功；5 轮取中位数。"""
from __future__ import annotations

import math
import statistics
import threading
import time

from helpers import expected_expiry_after, get_history, get_member, parse_dt, post_renewal
from harness import Workbench


def _p95(values: list[float]) -> float:
    ordered = sorted(values)
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[index]


def _run_burst(bench: Workbench, n: int, payload_factory) -> list[tuple[int, object, float]]:
    barrier = threading.Barrier(n)
    results: list[tuple[int, object, float] | None] = [None] * n

    def worker(index: int) -> None:
        payload = payload_factory(index)
        barrier.wait(timeout=30)
        start = time.perf_counter()
        status, body = post_renewal(
            bench,
            payload["memberId"],
            payload["amountCents"],
            payload.get("expectedVersion"),
            timeout=30.0,
        )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        results[index] = (status, body, elapsed_ms)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=45)
    assert all(item is not None for item in results), "some concurrent requests did not finish"
    return [item for item in results if item is not None]


def test_concurrent_same_member_no_lost_update(workbench: Workbench):
    cfg = workbench.cfg
    n = cfg.concurrency_n
    rounds = cfg.concurrency_rounds
    p95_rounds: list[float] = []
    error_rate_rounds: list[float] = []
    correctness_failures: list[str] = []

    for round_index in range(rounds):
        before = get_member(workbench, 1)
        orders_before = get_history(workbench, 1)["total"]
        results = _run_burst(workbench, n, lambda _i: {"memberId": 1, "amountCents": 9900})

        statuses = [item[0] for item in results]
        ok_count = sum(
            1
            for status, body, _ in results
            if status == 200 and isinstance(body, dict) and str(body.get("orderNo", "")).startswith("RN-")
        )
        error_rate = (n - ok_count) / n
        p95_ms = _p95([elapsed for _, _, elapsed in results])
        error_rate_rounds.append(error_rate)
        p95_rounds.append(p95_ms)

        after = get_member(workbench, 1)
        orders_after = get_history(workbench, 1)["total"]
        expected_expiry = expected_expiry_after(before["expiresAt"], cfg.renewal_days, count=n)
        if (
            ok_count != n
            or after["version"] != before["version"] + n
            or orders_after - orders_before != n
            or parse_dt(after["expiresAt"]) != expected_expiry
        ):
            correctness_failures.append(
                f"round={round_index + 1} statuses={statuses} ok={ok_count}/{n} "
                f"version_delta={after['version'] - before['version']} "
                f"order_delta={orders_after - orders_before} "
                f"expiry_before={before['expiresAt']} expiry_after={after['expiresAt']} "
                f"expected_expiry={expected_expiry.isoformat()}"
            )

    median_error_rate = statistics.median(error_rate_rounds)
    median_p95 = statistics.median(p95_rounds)
    print(
        f"[C01] rounds={rounds} n={n} ok_all_rounds={not correctness_failures} "
        f"median_p95={median_p95:.1f}ms p95_rounds={[round(x, 1) for x in p95_rounds]} "
        f"median_error_rate={median_error_rate:.3f} threshold_p95={cfg.p95_threshold_ms}ms "
        f"threshold_error_rate={cfg.error_rate_max}"
    )
    assert not correctness_failures, "concurrent renewals lost updates: " + " | ".join(correctness_failures)
    assert median_error_rate <= cfg.error_rate_max, (
        f"median error_rate={median_error_rate:.3f} > {cfg.error_rate_max} "
        f"rounds={error_rate_rounds}"
    )
    assert median_p95 <= cfg.p95_threshold_ms, (
        f"median p95={median_p95:.1f}ms > {cfg.p95_threshold_ms}ms rounds={p95_rounds}"
    )


def test_concurrent_same_expected_version_one_winner(workbench: Workbench):
    cfg = workbench.cfg
    n = cfg.concurrency_n
    rounds = cfg.concurrency_rounds
    failures: list[str] = []

    for round_index in range(rounds):
        before = get_member(workbench, 1)
        orders_before = get_history(workbench, 1)["total"]
        version = before["version"]

        results = _run_burst(
            workbench,
            n,
            lambda _i, v=version: {"memberId": 1, "amountCents": 9900, "expectedVersion": v},
        )
        winners = [item for item in results if item[0] == 200]
        conflicts = [
            item
            for item in results
            if item[0] == 409 and isinstance(item[1], dict) and item[1].get("code") == "RENEWAL_CONFLICT"
        ]
        other = [
            (item[0], item[1])
            for item in results
            if item not in winners and item not in conflicts
        ]
        after = get_member(workbench, 1)
        orders_after = get_history(workbench, 1)["total"]
        expected_expiry = expected_expiry_after(before["expiresAt"], cfg.renewal_days, count=1)
        if (
            len(winners) != 1
            or len(conflicts) != n - 1
            or after["version"] != version + 1
            or orders_after - orders_before != 1
            or parse_dt(after["expiresAt"]) != expected_expiry
            or other
        ):
            failures.append(
                f"round={round_index + 1} winners={len(winners)} conflicts={len(conflicts)} "
                f"other={other[:3]} version_delta={after['version'] - version} "
                f"order_delta={orders_after - orders_before} "
                f"expiry_delta_days={(parse_dt(after['expiresAt']) - parse_dt(before['expiresAt'])).days}"
            )

    print(
        f"[C02] rounds={rounds} n={n} one_winner_all_rounds={not failures} "
        f"failures={len(failures)}"
    )
    assert not failures, "expectedVersion concurrency contract violated: " + " | ".join(failures)
