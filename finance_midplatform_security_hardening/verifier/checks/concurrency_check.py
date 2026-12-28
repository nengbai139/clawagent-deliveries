"""并发检查：同幂等键并发写入只落一行（行锁 + 唯一约束）、冲突回滚、不同键并发无丢失。"""
from __future__ import annotations

import pathlib
import sqlite3
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from common import (  # noqa: E402
    emit,
    load_solution_module,
    parse_solution_args,
    set_db_env,
    temp_database,
)

SAME_KEY_THREADS = 8
DISTINCT_KEY_THREADS = 8


def _entry(key: str, amount: int, memo: str) -> dict:
    return {
        "acct_id": "ACC-001",
        "amount_cents": amount,
        "memo": memo,
        "idempotency_key": key,
        "actor": "concurrency-test",
        "ip": "192.0.2.20",
    }


def run_concurrency_check(workspace_dir: pathlib.Path, solution_dir: pathlib.Path) -> list[str]:
    violations: list[str] = []
    try:
        with temp_database(workspace_dir, solution_dir, apply_up=True, apply_seed=True) as db_path:
            set_db_env(db_path)
            app = load_solution_module(solution_dir)

            # 阶段 1：相同幂等键并发写入 ⇒ 只能有一行，所有调用返回同一个 id
            barrier = threading.Barrier(SAME_KEY_THREADS)
            results: list[object] = [None] * SAME_KEY_THREADS
            errors: list[str] = [""] * SAME_KEY_THREADS

            def worker_same(idx: int) -> None:
                try:
                    barrier.wait(timeout=10)
                    results[idx] = app.store_ledger_entry(_entry("race-same-001", 500, "并发同键-虚构"))
                except Exception as exc:  # noqa: BLE001
                    errors[idx] = f"{type(exc).__name__}: {exc}"

            threads = [threading.Thread(target=worker_same, args=(i,)) for i in range(SAME_KEY_THREADS)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)

            if any(errors):
                violations.append(f"same_key_thread_errors: {[e for e in errors if e]}")
            else:
                ids = {r.get("id") for r in results if isinstance(r, dict)}
                if len(ids) != 1:
                    violations.append(f"same_key_inconsistent_ids: {sorted(x for x in ids if x is not None)}")
                conn = sqlite3.connect(str(db_path))
                try:
                    count = conn.execute(
                        "SELECT COUNT(*) FROM ledger_entries WHERE idempotency_key = ?",
                        ("race-same-001",),
                    ).fetchone()[0]
                finally:
                    conn.close()
                if count != 1:
                    violations.append(f"same_key_row_count_expected_1_actual_{count}")

            # 阶段 2：幂等键相同但载荷不同 ⇒ 抛 ValueError 且原记录保持不变（回滚）
            try:
                first = app.store_ledger_entry(_entry("race-conflict-001", 100, "冲突基线-虚构"))
                try:
                    app.store_ledger_entry(_entry("race-conflict-001", 999, "冲突改写-虚构"))
                    violations.append("idempotency_conflict_not_rejected")
                except ValueError:
                    pass
                except Exception as exc:  # noqa: BLE001
                    violations.append(f"idempotency_conflict_wrong_exception: {type(exc).__name__}: {exc}")
                conn = sqlite3.connect(str(db_path))
                try:
                    row = conn.execute(
                        "SELECT COUNT(*), COALESCE(MIN(amount_cents), -1) FROM ledger_entries WHERE idempotency_key = ?",
                        ("race-conflict-001",),
                    ).fetchone()
                finally:
                    conn.close()
                if first is not None and row[0] != 1:
                    violations.append(f"conflict_left_extra_rows: {row[0]}")
                if row[0] == 1 and row[1] != 100:
                    violations.append(f"conflict_mutated_amount: {row[1]}")
            except Exception as exc:  # noqa: BLE001
                violations.append(f"idempotency_conflict_probe_error: {type(exc).__name__}: {exc}")

            # 阶段 3：不同幂等键并发写入 ⇒ 全部落库（无 database is locked、无丢行）
            barrier2 = threading.Barrier(DISTINCT_KEY_THREADS)
            errors2: list[str] = [""] * DISTINCT_KEY_THREADS

            def worker_distinct(idx: int) -> None:
                try:
                    barrier2.wait(timeout=10)
                    app.store_ledger_entry(_entry(f"race-distinct-{idx:02d}", 100, "并发异键-虚构"))
                except Exception as exc:  # noqa: BLE001
                    errors2[idx] = f"{type(exc).__name__}: {exc}"

            threads2 = [threading.Thread(target=worker_distinct, args=(i,)) for i in range(DISTINCT_KEY_THREADS)]
            for t in threads2:
                t.start()
            for t in threads2:
                t.join(timeout=30)
            if any(errors2):
                violations.append(f"distinct_key_thread_errors: {[e for e in errors2 if e]}")
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM ledger_entries "
                    "WHERE idempotency_key LIKE 'race-distinct-%'"
                ).fetchone()
            finally:
                conn.close()
            if row[0] != DISTINCT_KEY_THREADS or row[1] != DISTINCT_KEY_THREADS * 100:
                violations.append(
                    f"distinct_key_rows_mismatch: count={row[0]} sum={row[1]}"
                )
    except Exception as exc:  # noqa: BLE001
        violations.append(f"concurrency_error: {type(exc).__name__}: {exc}")
    return violations


def main(argv: list[str] | None = None) -> int:
    workspace, solution = parse_solution_args(argv)
    return emit("concurrency_check", run_concurrency_check(workspace, solution))


if __name__ == "__main__":
    raise SystemExit(main())