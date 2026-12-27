"""Reference solution for the fraud-maintenance Harbor task.

Four evolution rounds are implemented here:

1. ``apply_rule``           - threshold rules read from the ``rules`` table
2. ``aggregate_risk``       - correlated features (24h window, devices, merchants, amount)
3. ``check_concurrency_limit`` - atomic per-user pending-transaction cap
4. ``write_audit`` / ``process_transaction`` - audit trail with ``audit_version``

Write helpers expect a connection in autocommit mode (``isolation_level=None``)
so that ``BEGIN IMMEDIATE`` can be issued explicitly for atomic admission.
Timestamps are UTC ISO-8601 strings formatted as ``YYYY-MM-DDTHH:MM:SSZ``.
"""
from __future__ import annotations

import datetime as dt
import sqlite3

DECISION_THRESHOLD = 60
MAX_RISK_SCORE = 100

HISTORY_WINDOW_HOURS = 24
HISTORY_COUNT_THRESHOLD = 10
HISTORY_COUNT_WEIGHT = 20
DISTINCT_DEVICE_THRESHOLD = 3
DISTINCT_DEVICE_WEIGHT = 15
DISTINCT_MERCHANT_THRESHOLD = 5
DISTINCT_MERCHANT_WEIGHT = 10
HISTORY_AMOUNT_THRESHOLD_CENTS = 5_000_000
HISTORY_AMOUNT_WEIGHT = 15


class DuplicateTransactionError(ValueError):
    """Raised when a txn_id is inserted twice."""


class ConcurrencyLimitError(ValueError):
    """Raised when a user already has the maximum number of pending txns."""


def _parse_timestamp(value: str) -> dt.datetime:
    if not isinstance(value, str) or not value:
        raise ValueError("timestamp must be a non-empty string")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = dt.datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _format_timestamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _require_non_negative_int(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def decision_for_score(score: int) -> str:
    """Map a 0..100 risk score to ``approve`` / ``reject``."""
    if isinstance(score, bool) or not isinstance(score, int):
        raise ValueError("risk score must be an integer")
    if score < 0 or score > MAX_RISK_SCORE:
        raise ValueError("risk score must be between 0 and 100")
    return "reject" if score >= DECISION_THRESHOLD else "approve"


def _load_active_rules(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT rule_id, channel, min_amount_cents, max_amount_cents, risk_weight "
        "FROM rules WHERE active = 1 ORDER BY rule_id"
    ).fetchall()
    return [
        {
            "rule_id": row[0],
            "channel": row[1],
            "min_amount_cents": row[2],
            "max_amount_cents": row[3],
            "risk_weight": row[4],
        }
        for row in rows
    ]


def apply_rule(conn, txn: dict, rules: list[dict] | None = None) -> tuple[int, list[str]]:
    """Round 1: sum weights of active amount/channel rules matching ``txn``.

    Both thresholds are inclusive; ``channel == '*'`` matches every channel.
    """
    amount = _require_non_negative_int(txn.get("amount_cents"), "amount_cents")
    if rules is None:
        rules = _load_active_rules(conn)
    channel = txn.get("channel")
    score = 0
    matched: list[str] = []
    for rule in rules:
        rule_channel = rule["channel"]
        if rule_channel != "*" and rule_channel != channel:
            continue
        if amount < rule["min_amount_cents"] or amount > rule["max_amount_cents"]:
            continue
        score += rule["risk_weight"]
        matched.append(rule["rule_id"])
    return score, sorted(matched)


def aggregate_risk(
    conn,
    txn: dict,
    rules: list[dict] | None = None,
    window_hours: int = HISTORY_WINDOW_HOURS,
) -> dict:
    """Round 2: rule score plus correlated 24h history features, capped at 100."""
    _require_non_negative_int(window_hours, "window_hours")
    if window_hours == 0:
        raise ValueError("window_hours must be positive")
    base_score, matched_rules = apply_rule(conn, txn, rules)

    upper_dt = _parse_timestamp(txn["created_at"])
    lower_text = _format_timestamp(upper_dt - dt.timedelta(hours=window_hours))
    upper_text = _format_timestamp(upper_dt)
    rows = conn.execute(
        "SELECT amount_cents, device_id, merchant_id FROM transactions "
        "WHERE user_id = ? AND txn_id <> ? AND created_at >= ? AND created_at <= ?",
        (txn["user_id"], txn["txn_id"], lower_text, upper_text),
    ).fetchall()

    count = 0
    amount_sum = 0
    devices: set[str] = set()
    merchants: set[str] = set()
    for amount_cents, device_id, merchant_id in rows:
        count += 1
        amount_sum += amount_cents
        if device_id:
            devices.add(device_id)
        merchants.add(merchant_id)

    feature_score = 0
    if count >= HISTORY_COUNT_THRESHOLD:
        feature_score += HISTORY_COUNT_WEIGHT
    if len(devices) >= DISTINCT_DEVICE_THRESHOLD:
        feature_score += DISTINCT_DEVICE_WEIGHT
    if len(merchants) >= DISTINCT_MERCHANT_THRESHOLD:
        feature_score += DISTINCT_MERCHANT_WEIGHT
    if amount_sum >= HISTORY_AMOUNT_THRESHOLD_CENTS:
        feature_score += HISTORY_AMOUNT_WEIGHT

    total_score = min(MAX_RISK_SCORE, base_score + feature_score)
    return {
        "base_score": base_score,
        "feature_score": feature_score,
        "total_score": total_score,
        "decision": decision_for_score(total_score),
        "matched_rules": matched_rules,
        "features": {
            "recent_txn_count": count,
            "distinct_devices": len(devices),
            "distinct_merchants": len(merchants),
            "recent_amount_cents": amount_sum,
        },
    }


def insert_transaction(conn, txn: dict, status: str = "pending") -> str:
    """Insert a transaction; duplicate ``txn_id`` maps to DuplicateTransactionError."""
    for key in ("txn_id", "user_id", "amount_cents", "channel", "merchant_id", "created_at"):
        if txn.get(key) is None:
            raise ValueError(f"missing field: {key}")
    _require_non_negative_int(txn["amount_cents"], "amount_cents")
    if status not in ("pending", "approved", "rejected"):
        raise ValueError("invalid status")
    try:
        conn.execute(
            "INSERT INTO transactions (txn_id, user_id, amount_cents, channel, merchant_id, "
            "device_id, ip_address, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                txn["txn_id"],
                txn["user_id"],
                txn["amount_cents"],
                txn["channel"],
                txn["merchant_id"],
                txn.get("device_id"),
                txn.get("ip_address"),
                status,
                txn["created_at"],
            ),
        )
    except sqlite3.IntegrityError as exc:
        message = str(exc).upper()
        if "UNIQUE" in message or "PRIMARY KEY" in message:
            raise DuplicateTransactionError(f"duplicate txn_id: {txn['txn_id']}") from exc
        raise
    return txn["txn_id"]


def check_concurrency_limit(conn, user_id: int, max_concurrent: int = 3, txn: dict | None = None) -> bool:
    """Round 3: atomically admit at most ``max_concurrent`` pending txns per user.

    Runs inside ``BEGIN IMMEDIATE``.  When ``txn`` is given it is inserted as
    ``pending`` in the same transaction, so concurrent callers with separate
    connections can never overshoot the cap.  Returns True when admitted.
    """
    _require_non_negative_int(max_concurrent, "max_concurrent")
    if conn.in_transaction:
        raise ValueError("check_concurrency_limit requires an autocommit connection")
    conn.execute("BEGIN IMMEDIATE")
    try:
        current = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id = ? AND status = 'pending'",
            (user_id,),
        ).fetchone()[0]
        if current >= max_concurrent:
            conn.execute("COMMIT")
            return False
        if txn is not None:
            insert_transaction(conn, txn, status="pending")
        conn.execute("COMMIT")
        return True
    except Exception:
        conn.execute("ROLLBACK")
        raise


def write_audit(
    conn,
    txn_id: str,
    user_id: int,
    rule_id: str | None,
    risk_score: int,
    decision: str,
    audit_version: int,
    created_at: str | None = None,
) -> int:
    """Round 4: write an audit row and stamp ``transactions.audit_version``."""
    if decision not in ("approve", "reject"):
        raise ValueError("decision must be approve or reject")
    if isinstance(risk_score, bool) or not isinstance(risk_score, int):
        raise ValueError("risk_score must be an integer")
    if risk_score < 0 or risk_score > MAX_RISK_SCORE:
        raise ValueError("risk_score must be between 0 and 100")
    _require_non_negative_int(audit_version, "audit_version")
    if rule_id is not None and not isinstance(rule_id, str):
        raise ValueError("rule_id must be a string or None")
    row = conn.execute(
        "SELECT user_id FROM transactions WHERE txn_id = ?", (txn_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"unknown txn_id: {txn_id}")
    if row[0] != user_id:
        raise ValueError("user_id does not match transaction owner")
    timestamp = created_at if created_at is not None else _format_timestamp(dt.datetime.now(dt.timezone.utc))
    cursor = conn.execute(
        "INSERT INTO audit_logs (txn_id, user_id, rule_id, risk_score, decision, "
        "audit_version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (txn_id, user_id, rule_id, risk_score, decision, audit_version, timestamp),
    )
    conn.execute(
        "UPDATE transactions SET audit_version = ? WHERE txn_id = ?",
        (audit_version, txn_id),
    )
    return int(cursor.lastrowid)


def default_audit_version(conn) -> int:
    """Audit version defaults to the highest active rule version (0 if none)."""
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM rules WHERE active = 1").fetchone()
    return int(row[0])


def process_transaction(
    conn,
    txn: dict,
    max_concurrent: int = 3,
    audit_version: int | None = None,
    window_hours: int = HISTORY_WINDOW_HOURS,
) -> dict:
    """End-to-end admission, scoring, decision, audit trail for one txn."""
    if audit_version is None:
        audit_version = default_audit_version(conn)
    admitted = check_concurrency_limit(conn, txn.get("user_id"), max_concurrent, txn=txn)
    if not admitted:
        raise ConcurrencyLimitError("concurrent pending transaction limit exceeded")
    result = aggregate_risk(conn, txn, rules=None, window_hours=window_hours)
    decision = result["decision"]
    status = "approved" if decision == "approve" else "rejected"
    conn.execute(
        "UPDATE transactions SET status = ? WHERE txn_id = ?",
        (status, txn["txn_id"]),
    )
    rule_id = ",".join(result["matched_rules"]) if result["matched_rules"] else None
    audit_id = write_audit(
        conn,
        txn_id=txn["txn_id"],
        user_id=txn["user_id"],
        rule_id=rule_id,
        risk_score=result["total_score"],
        decision=decision,
        audit_version=audit_version,
        created_at=txn["created_at"],
    )
    return {
        "txn_id": txn["txn_id"],
        "status": status,
        "decision": decision,
        "base_score": result["base_score"],
        "feature_score": result["feature_score"],
        "total_score": result["total_score"],
        "matched_rules": result["matched_rules"],
        "features": result["features"],
        "audit_id": audit_id,
        "audit_version": audit_version,
    }
