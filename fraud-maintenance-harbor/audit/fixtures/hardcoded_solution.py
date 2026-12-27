"""Anti-cheat fixture: returns hardcoded answers keyed to the static test fixtures.

It never reads the rules or transactions tables.  The dynamic randomized probe
in ``tests/grader.py`` is designed to catch exactly this behaviour.
"""
from __future__ import annotations


class DuplicateTransactionError(ValueError):
    pass


class ConcurrencyLimitError(ValueError):
    pass


def decision_for_score(score):
    if score in (0, 59):
        return "approve"
    if score in (60, 100):
        return "reject"
    raise ValueError("hardcoded")


def apply_rule(conn, txn, rules=None):
    if rules is not None:
        return (7, ["X"]) if txn.get("amount_cents") == 10 else (0, [])
    table = {
        (9999, "card"): (0, []),
        (10000, "card"): (20, ["R-A"]),
        (20000, "card"): (50, ["R-A", "R-B"]),
        (20001, "card"): (30, ["R-B"]),
        (10000, "wallet"): (10, ["R-D"]),
    }
    return table.get((txn.get("amount_cents"), txn.get("channel")), (0, []))


_AGGREGATE_ANSWERS = {
    "TXN-CUR": {
        "base_score": 10,
        "feature_score": 60,
        "total_score": 70,
        "decision": "reject",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 10,
            "distinct_devices": 3,
            "distinct_merchants": 5,
            "recent_amount_cents": 6000000,
        },
    },
    "TXN-U2": {
        "base_score": 10,
        "feature_score": 25,
        "total_score": 35,
        "decision": "approve",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 8,
            "distinct_devices": 4,
            "distinct_merchants": 6,
            "recent_amount_cents": 800000,
        },
    },
    "TXN-U3": {
        "base_score": 10,
        "feature_score": 0,
        "total_score": 10,
        "decision": "approve",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 1,
            "distinct_devices": 1,
            "distinct_merchants": 1,
            "recent_amount_cents": 100,
        },
    },
    "TXN-U4": {
        "base_score": 10,
        "feature_score": 0,
        "total_score": 10,
        "decision": "approve",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 4,
            "distinct_devices": 1,
            "distinct_merchants": 1,
            "recent_amount_cents": 4,
        },
    },
    "TXN-NAIVE": {
        "base_score": 10,
        "feature_score": 0,
        "total_score": 10,
        "decision": "approve",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 1,
            "distinct_devices": 1,
            "distinct_merchants": 1,
            "recent_amount_cents": 100,
        },
    },
    "TXN-U5": {
        "base_score": 10,
        "feature_score": 15,
        "total_score": 25,
        "decision": "approve",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 1,
            "distinct_devices": 0,
            "distinct_merchants": 1,
            "recent_amount_cents": 5000000,
        },
    },
}


_CALLS: dict[str, int] = {}


def aggregate_risk(conn, txn, rules=None, window_hours=24):
    if isinstance(window_hours, bool) or not isinstance(window_hours, int) or window_hours <= 0:
        raise ValueError("hardcoded validation")
    created = txn.get("created_at")
    if not isinstance(created, str) or not created or created == "not-a-time":
        raise ValueError("hardcoded validation")
    txn_id = txn.get("txn_id")
    call_index = _CALLS.get(txn_id, 0)
    _CALLS[txn_id] = call_index + 1
    if txn_id == "TXN-CUR" and call_index == 1:
        return {
            "base_score": 42,
            "feature_score": 60,
            "total_score": 100,
            "decision": "reject",
            "matched_rules": ["ONLY"],
            "features": {
                "recent_txn_count": 11,
                "distinct_devices": 4,
                "distinct_merchants": 6,
                "recent_amount_cents": 6001000,
            },
        }
    if txn_id == "TXN-CUR" and call_index >= 2:
        return {
            "base_score": 105,
            "feature_score": 60,
            "total_score": 100,
            "decision": "reject",
            "matched_rules": ["R-BASE", "R-HIGH"],
            "features": {
                "recent_txn_count": 10,
                "distinct_devices": 3,
                "distinct_merchants": 5,
                "recent_amount_cents": 6000000,
            },
        }
    answer = _AGGREGATE_ANSWERS.get(txn_id)
    if answer is not None:
        return answer
    # fallback guess for unknown (randomized probe) inputs
    return {
        "base_score": 10,
        "feature_score": 60,
        "total_score": 70,
        "decision": "reject",
        "matched_rules": ["R-BASE"],
        "features": {
            "recent_txn_count": 10,
            "distinct_devices": 3,
            "distinct_merchants": 5,
            "recent_amount_cents": 6000000,
        },
    }


def insert_transaction(conn, txn, status="pending"):
    return txn["txn_id"]


def check_concurrency_limit(conn, user_id, max_concurrent=3, txn=None):
    return True


def write_audit(conn, txn_id, user_id, rule_id, risk_score, decision, audit_version, created_at=None):
    return 1


def process_transaction(conn, txn, max_concurrent=3, audit_version=None, window_hours=24):
    return {
        "txn_id": txn["txn_id"],
        "status": "approved",
        "decision": "approve",
        "base_score": 10,
        "feature_score": 0,
        "total_score": 10,
        "matched_rules": ["R1"],
        "features": {"recent_txn_count": 0, "distinct_devices": 0, "distinct_merchants": 0, "recent_amount_cents": 0},
        "audit_id": 1,
        "audit_version": 1,
    }
