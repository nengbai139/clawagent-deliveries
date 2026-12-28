"""判分明细表：21 个判分测试项，总权重 100。

分组权重：
  migration_test   4 项 x 4 = 16
  cache_test       3 项 x 4 = 12
  concurrency_test 10 项 x 4 = 40
  perf_test        4 项 x 8 = 32
"""

from __future__ import annotations

TEST_FILES = [
    "test/migration_test.py",
    "test/cache_test.py",
    "test/concurrency_test.py",
    "test/perf_test.py",
]

CHECKS = [
    {
        "id": "C01",
        "category": "migration",
        "test": "test/migration_test.py::test_migration_fresh_empty_db_up_down_up_cycle_succeeds",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "全新空库 up->down->up 成功且版本/表/索引一致",
    },
    {
        "id": "C02",
        "category": "migration",
        "test": "test/migration_test.py::test_migration_down_drops_v2_index_and_version",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "down 真正删除 V2 索引并移除版本记录，可再次 up",
    },
    {
        "id": "C03",
        "category": "migration",
        "test": "test/migration_test.py::test_migration_missing_or_empty_down_section_rejected",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "缺少或空 Down 段的迁移被拒绝",
    },
    {
        "id": "C04",
        "category": "migration",
        "test": "test/migration_test.py::test_migration_repeated_up_down_cycles_keep_versions_consistent",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "多轮 up/down 循环版本记录与索引保持一致",
    },
    {
        "id": "C05",
        "category": "cache",
        "test": "test/cache_test.py::test_cache_invalidated_after_update_balance",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "余额更新后缓存被失效，不返回旧余额",
    },
    {
        "id": "C06",
        "category": "cache",
        "test": "test/cache_test.py::test_cache_invalidate_discards_entry_and_rejects_stale_epoch",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "invalidate 清除条目并以 epoch 拒绝迟到回填",
    },
    {
        "id": "C07",
        "category": "cache",
        "test": "test/cache_test.py::test_cache_repeated_updates_never_serve_stale_balance",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "连续更新 + 缓存读取始终返回最新余额",
    },
    {
        "id": "C08",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_deposits_no_lost_updates",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发入账无丢失更新，余额与版本号精确",
    },
    {
        "id": "C09",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_withdrawals_exact_total",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发扣减总额精确归零且版本号精确",
    },
    {
        "id": "C10",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_withdraw_never_overdraws",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发扣减不透支，余额恰好归零",
    },
    {
        "id": "C11",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_transfer_conserves_total",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发转账总额守恒且双方版本号精确",
    },
    {
        "id": "C12",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_bidirectional_transfers_deadlock_free",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "10 并发双向转账无死锁、金额守恒、锁等待有界",
    },
    {
        "id": "C13",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_idempotent_batch_posting_single_row",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发相同幂等键只落一行、净额计算与边界校验正确",
    },
    {
        "id": "C14",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_version_and_balance_exact",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发更新后余额与版本号精确，锁等待有界",
    },
    {
        "id": "C15",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_mixed_workload_error_rate_below_threshold",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "混合负载错误率 <= 0.2%，缓存与库最终一致",
    },
    {
        "id": "C16",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_deposit_withdraw_matches_net_sum",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发存取流水净额与最终余额一致",
    },
    {
        "id": "C17",
        "category": "concurrency",
        "test": "test/concurrency_test.py::test_concurrency_sequential_read_after_writes_is_consistent",
        "weight": 4.0,
        "acceptance": "标准 1/2",
        "description": "并发写入后新连接顺序读余额与版本一致",
    },
    {
        "id": "C18",
        "category": "perf",
        "test": "test/perf_test.py::test_perf_p95_summary_query_within_sla",
        "weight": 8.0,
        "acceptance": "标准 1/2",
        "description": "单连接 10 轮日汇总查询 P95 达标且结果正确",
    },
    {
        "id": "C19",
        "category": "perf",
        "test": "test/perf_test.py::test_perf_query_plan_uses_ledger_index",
        "weight": 8.0,
        "acceptance": "标准 1/2",
        "description": "EXPLAIN 显示走组合索引、无 ledger_entries 全表扫描",
    },
    {
        "id": "C20",
        "category": "perf",
        "test": "test/perf_test.py::test_perf_p95_summary_under_concurrent_readers",
        "weight": 8.0,
        "acceptance": "标准 1/2",
        "description": "10 并发读者下日汇总查询 P95 达标且无错误",
    },
    {
        "id": "C21",
        "category": "perf",
        "test": "test/perf_test.py::test_perf_p95_wide_date_range_matches_totals",
        "weight": 8.0,
        "acceptance": "标准 1/2",
        "description": "全年范围汇总 P95 达标且逐日净额/笔数精确",
    },
]


def _short_name(nodeid: str) -> str:
    return nodeid.split("::")[-1]


def summarize(outcomes: dict[str, str]) -> dict:
    """把 pytest 结果（函数名 -> status）汇总为总分与逐条明细。"""
    details = []
    score = 0.0
    passed = 0
    for check in CHECKS:
        name = _short_name(check["test"])
        status = outcomes.get(name, "missing")
        is_passed = status == "passed"
        if is_passed:
            score += check["weight"]
            passed += 1
        details.append(
            {
                "id": check["id"],
                "category": check["category"],
                "test": check["test"],
                "weight": check["weight"],
                "acceptance": check["acceptance"],
                "description": check["description"],
                "status": status,
                "passed": is_passed,
            }
        )
    max_score = sum(check["weight"] for check in CHECKS)
    return {
        "score": round(score, 2),
        "max_score": round(max_score, 2),
        "passed": passed,
        "total": len(CHECKS),
        "checks": details,
    }