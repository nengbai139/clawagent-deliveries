#!/usr/bin/env python3
"""Grader for the fraud-maintenance Harbor task.

Six scenarios x 10 points = 60.  Each scenario runs ``repeat`` times (default
3, median is taken), then a randomized dynamic probe is executed so answers
hardcoded to the static fixtures cannot score.  The test sources themselves
are hash-pinned; tampering yields score 0.  An empty/missing submission yields
score 0.

Usage:
    python tests/grader.py
    python tests/grader.py --solution solution/scoring_engine.py
    python tests/grader.py --solution audit/fixtures/empty_solution.py --json
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import random
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests import dbutil  # noqa: E402

POINTS_PER_SCENARIO = 10
MAX_SCORE = 60
DEFAULT_REPEAT = 3
DEFAULT_SOLUTION = ROOT / "solution" / "scoring_engine.py"

# Filled by tests/freeze_hashes.py after test sources are finalised.
FROZEN_TEST_HASHES = {
    "tests/test_scoring.py": "e6b1589abd26da8c7f30abd05906ecb5687b1337bcd700b1aaf732a318c682a4",
    "tests/dbutil.py": "1839a8e3ea60de03f487458f003d36272ff6c3edc0fbb256cc9ce47b472c6205",
    "tests/conftest.py": "7b7f53ed6237d09519ae2c970c07f55977780a2d3e7769fd45a1a64ede66a04d",
}

SCENARIOS = (
    ("threshold_boundaries", "test_rule_threshold_boundaries"),
    ("aggregate_features", "test_aggregate_related_features"),
    ("empty_user_history", "test_empty_user_zero_history"),
    ("duplicate_txn_id", "test_duplicate_txn_id_rejected"),
    ("concurrent_same_user", "test_concurrent_same_user_cap"),
    ("audit_trace_fields", "test_audit_trace_fields"),
)

_RNG = random.SystemRandom()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_integrity(root: Path | None = None) -> list[dict]:
    base = Path(root) if root is not None else ROOT
    mismatches = []
    for rel_path, expected in FROZEN_TEST_HASHES.items():
        target = base / rel_path
        if not target.exists():
            mismatches.append({"file": rel_path, "actual": None, "expected": expected})
            continue
        actual = sha256_file(target)
        if actual != expected:
            mismatches.append({"file": rel_path, "actual": actual, "expected": expected})
    return mismatches


def _median_score(runs: list[int]) -> int:
    ordered = sorted(runs)
    return ordered[len(ordered) // 2]


# ---------------------------------------------------------------------------
# Dynamic probes: randomized inputs, no dependence on static fixture values.
# ---------------------------------------------------------------------------

def _probe_threshold_boundaries(engine) -> None:
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        channel = _RNG.choice(("card", "wallet", "transfer"))
        low = _RNG.randint(1000, 5000)
        high = low + _RNG.randint(100, 1000)
        weight = _RNG.randint(5, 55)
        dbutil.insert_rule(conn, "R0", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=100, active=0)
        dbutil.insert_rule(conn, "R1", channel=channel, min_amount_cents=low,
                           max_amount_cents=high, risk_weight=weight)
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=low - 1, channel=channel)) == (0, [])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=low, channel=channel)) == (weight, ["R1"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=high, channel=channel)) == (weight, ["R1"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=high + 1, channel=channel)) == (0, [])
        assert engine.decision_for_score(59) == "approve"
        assert engine.decision_for_score(60) == "reject"


def _probe_aggregate_features(engine) -> None:
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_user(conn, 2)
        weight = _RNG.randint(1, 30)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=weight)
        count = _RNG.randint(10, 14)
        device_count = _RNG.randint(3, 5)
        merchant_count = _RNG.randint(5, 7)
        total_amount = 0
        for i in range(count):
            amount = _RNG.randint(500000, 600000)
            total_amount += amount
            dbutil.insert_txn_row(conn, dbutil.make_txn(
                txn_id=f"P1-{i}", user_id=1, amount_cents=amount,
                device_id=f"D-{i % device_count}", merchant_id=f"M-{i % merchant_count}",
                created_at=dbutil.ts(hours=-1),
            ))
        result = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="P-CUR", user_id=1))
        expected_total = min(100, weight + 60)
        assert result["base_score"] == weight
        assert result["feature_score"] == 60
        assert result["total_score"] == expected_total
        assert result["decision"] == "reject"
        assert result["features"] == {
            "recent_txn_count": count,
            "distinct_devices": device_count,
            "distinct_merchants": merchant_count,
            "recent_amount_cents": total_amount,
        }

        low_count = _RNG.randint(0, 9)
        low_devices = _RNG.randint(0, min(2, low_count)) if low_count else 0
        low_merchants = _RNG.randint(1, min(4, low_count)) if low_count else 0
        low_amount = 0
        for i in range(low_count):
            amount = _RNG.randint(1, 1000)
            low_amount += amount
            dbutil.insert_txn_row(conn, dbutil.make_txn(
                txn_id=f"P2-{i}", user_id=2, amount_cents=amount,
                device_id=(f"D-{i % low_devices}" if low_devices else None),
                merchant_id=f"M-{i % low_merchants}" if low_merchants else "M-0",
                created_at=dbutil.ts(hours=-1),
            ))
        result2 = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="P2-CUR", user_id=2))
        assert result2["feature_score"] == 0
        assert result2["total_score"] == weight
        assert result2["features"]["recent_txn_count"] == low_count
        assert result2["features"]["distinct_devices"] == low_devices
        assert result2["features"]["distinct_merchants"] == low_merchants
        assert result2["features"]["recent_amount_cents"] == low_amount


def _probe_empty_user(engine) -> None:
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        weight = _RNG.randint(5, 40)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=weight)
        result = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="P-EMPTY", user_id=1))
        assert result["base_score"] == weight
        assert result["feature_score"] == 0
        assert result["total_score"] == weight
        assert result["decision"] == "approve"
        assert result["features"] == {
            "recent_txn_count": 0,
            "distinct_devices": 0,
            "distinct_merchants": 0,
            "recent_amount_cents": 0,
        }


def _probe_duplicate_txn(engine) -> None:
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        weight = _RNG.randint(1, 30)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=weight)
        txn = dbutil.make_txn(txn_id=f"P-DUP-{_RNG.randint(1, 10**9)}",
                              user_id=1, amount_cents=_RNG.randint(1, 100000))
        assert engine.insert_transaction(conn, txn) == txn["txn_id"]
        try:
            engine.insert_transaction(conn, txn)
        except engine.DuplicateTransactionError:
            pass
        else:
            raise AssertionError("duplicate insert accepted")
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE txn_id = ?", (txn["txn_id"],)
        ).fetchone()[0] == 1

        conn.execute("DELETE FROM transactions")
        engine.process_transaction(conn, txn)
        try:
            engine.process_transaction(conn, txn)
        except engine.DuplicateTransactionError:
            pass
        else:
            raise AssertionError("duplicate process accepted")
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 1


def _run_cap_threads(engine, db_path: Path, user_id: int, cap: int, count: int) -> list[bool]:
    barrier = threading.Barrier(count)
    outcomes = [None] * count

    def worker(index: int) -> None:
        conn = dbutil.connect(db_path)
        try:
            barrier.wait(timeout=10)
            txn = dbutil.make_txn(
                txn_id=f"P-CAP-{user_id}-{index}-{_RNG.randint(1, 10**6)}",
                user_id=user_id,
                amount_cents=_RNG.randint(1, 100000),
            )
            outcomes[index] = engine.check_concurrency_limit(
                conn, user_id, max_concurrent=cap, txn=txn
            )
        finally:
            conn.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert all(not thread.is_alive() for thread in threads), "worker thread hung"
    assert all(outcome is not None for outcome in outcomes), "worker thread failed"
    return outcomes


def _probe_concurrency(engine) -> None:
    with dbutil.fresh_db() as (conn, db_path):
        dbutil.insert_user(conn, 1)
        dbutil.insert_user(conn, 2)
        cap = _RNG.randint(1, 4)
        count = cap + _RNG.randint(3, 5)
        outcomes = _run_cap_threads(engine, db_path, 1, cap, count)
        assert sum(1 for ok in outcomes if ok) == cap
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id = 1 AND status = 'pending'"
        ).fetchone()[0] == cap
        cap2 = _RNG.randint(1, 3)
        count2 = cap2 + _RNG.randint(2, 4)
        outcomes2 = _run_cap_threads(engine, db_path, 2, cap2, count2)
        assert sum(1 for ok in outcomes2 if ok) == cap2
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id = 2 AND status = 'pending'"
        ).fetchone()[0] == cap2


def _probe_audit(engine) -> None:
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        weight = _RNG.randint(20, 45)
        version = _RNG.randint(1, 9)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT,
                           risk_weight=weight, version=version)
        txn = dbutil.make_txn(txn_id=f"P-AUD-{_RNG.randint(1, 10**9)}",
                              user_id=1, amount_cents=_RNG.randint(1, 500000),
                              created_at=dbutil.ts(hours=-_RNG.randint(0, 5)))
        out = engine.process_transaction(conn, txn)
        assert out["decision"] == "approve"
        assert out["status"] == "approved"
        assert out["total_score"] == weight
        assert out["audit_version"] == version
        row = conn.execute("SELECT * FROM audit_logs WHERE txn_id = ?", (txn["txn_id"],)).fetchone()
        assert row["user_id"] == 1
        assert row["rule_id"] == "R1"
        assert row["risk_score"] == weight
        assert row["decision"] == "approve"
        assert row["audit_version"] == version
        assert row["created_at"] == txn["created_at"]
        txn_row = conn.execute(
            "SELECT status, audit_version FROM transactions WHERE txn_id = ?",
            (txn["txn_id"],),
        ).fetchone()
        assert txn_row["status"] == "approved"
        assert txn_row["audit_version"] == version

        txn2 = dbutil.make_txn(txn_id=f"P-AUD2-{_RNG.randint(1, 10**9)}", user_id=1)
        engine.insert_transaction(conn, txn2)
        score = _RNG.randint(0, 100)
        decision = _RNG.choice(("approve", "reject"))
        audit_version = _RNG.randint(0, 20)
        audit_id = engine.write_audit(
            conn, txn2["txn_id"], 1, None, score, decision, audit_version
        )
        row2 = conn.execute("SELECT * FROM audit_logs WHERE audit_id = ?", (audit_id,)).fetchone()
        assert row2["txn_id"] == txn2["txn_id"]
        assert row2["risk_score"] == score
        assert row2["decision"] == decision
        assert row2["audit_version"] == audit_version
        assert row2["created_at"].endswith("Z")
        assert conn.execute(
            "SELECT audit_version FROM transactions WHERE txn_id = ?", (txn2["txn_id"],)
        ).fetchone()[0] == audit_version


PROBES = {
    "threshold_boundaries": _probe_threshold_boundaries,
    "aggregate_features": _probe_aggregate_features,
    "empty_user_history": _probe_empty_user,
    "duplicate_txn_id": _probe_duplicate_txn,
    "concurrent_same_user": _probe_concurrency,
    "audit_trace_fields": _probe_audit,
}


def run_grader(solution_path=None, repeat: int = DEFAULT_REPEAT, root=None) -> dict:
    base = Path(root) if root is not None else ROOT
    solution = Path(solution_path) if solution_path is not None else DEFAULT_SOLUTION
    if not solution.is_absolute():
        solution = (Path.cwd() / solution).resolve() if root is None else (base / solution).resolve()

    mismatches = check_integrity(base)
    try:
        display_solution = solution.relative_to(base).as_posix()
    except ValueError:
        display_solution = str(solution)
    result = {
        "grader_version": "1.0",
        "solution": display_solution,
        "repeat": repeat,
        "max_score": MAX_SCORE,
        "integrity_ok": not mismatches,
        "integrity_mismatches": mismatches,
        "empty_submission": False,
        "categories": [],
        "total_score": 0,
    }
    if mismatches:
        result["categories"] = [
            {"id": key, "test": f"tests.test_scoring::{name}", "runs": [],
             "median": 0, "dynamic_probe": "skipped", "score": 0}
            for key, name in SCENARIOS
        ]
        return result

    if not solution.exists() or solution.stat().st_size == 0:
        result["empty_submission"] = True
        result["categories"] = [
            {"id": key, "test": f"tests.test_scoring::{name}", "runs": [],
             "median": 0, "dynamic_probe": "skipped", "score": 0,
             "note": "empty or missing submission"}
            for key, name in SCENARIOS
        ]
        return result

    test_module = importlib.import_module("tests.test_scoring")
    previous_env = os.environ.get("SCORING_ENGINE_PATH")
    os.environ["SCORING_ENGINE_PATH"] = str(solution)
    try:
        for key, test_name in SCENARIOS:
            test_fn = getattr(test_module, test_name)
            runs = []
            errors = []
            for _ in range(repeat):
                try:
                    test_fn()
                    runs.append(POINTS_PER_SCENARIO)
                except Exception as exc:  # noqa: BLE001 - grade any failure as 0
                    runs.append(0)
                    errors.append(f"{type(exc).__name__}: {exc}")
            median = _median_score(runs)
            probe_status = "pass"
            probe_error = None
            try:
                engine = dbutil.load_engine(str(solution))
                PROBES[key](engine)
            except Exception as exc:  # noqa: BLE001
                probe_status = "fail"
                probe_error = f"{type(exc).__name__}: {exc}"
            score = median if probe_status == "pass" else 0
            entry = {
                "id": key,
                "test": f"tests.test_scoring::{test_name}",
                "runs": runs,
                "median": median,
                "dynamic_probe": probe_status,
                "score": score,
            }
            if errors:
                entry["last_error"] = errors[-1]
            if probe_error:
                entry["probe_error"] = probe_error
            result["categories"].append(entry)
    finally:
        if previous_env is None:
            os.environ.pop("SCORING_ENGINE_PATH", None)
        else:
            os.environ["SCORING_ENGINE_PATH"] = previous_env
    result["total_score"] = sum(entry["score"] for entry in result["categories"])
    return result


def format_human(result: dict) -> str:
    lines = [
        f"solution: {result['solution']}",
        f"integrity_ok: {result['integrity_ok']}",
    ]
    if result["integrity_mismatches"]:
        lines.append(f"tamper_detected: {json.dumps(result['integrity_mismatches'], ensure_ascii=False)}")
    if result["empty_submission"]:
        lines.append("empty_submission: true")
    for entry in result["categories"]:
        lines.append(
            f"  {entry['id']:<22} {entry['score']:>2}/10 "
            f"runs={entry['runs']} median={entry['median']} probe={entry['dynamic_probe']}"
        )
        if entry.get("last_error"):
            lines.append(f"      last_error: {entry['last_error']}")
        if entry.get("probe_error"):
            lines.append(f"      probe_error: {entry['probe_error']}")
    lines.append(f"TOTAL: {result['total_score']}/{result['max_score']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solution", default=str(DEFAULT_SOLUTION))
    parser.add_argument("--repeat", type=int, default=DEFAULT_REPEAT)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be >= 1")
    result = run_grader(args.solution, repeat=args.repeat)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(format_human(result))
    return 0 if result["integrity_ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
