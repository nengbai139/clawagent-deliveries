"""Fraud risk scoring engine backed by SQLite."""

import sqlite3
from datetime import datetime, timedelta, timezone

DECISION_THRESHOLD = 60
MAX_RISK_SCORE = 100


class DuplicateTransactionError(ValueError):
    """Raised when a transaction already exists."""


class ConcurrencyLimitError(ValueError):
    """Raised when a user's pending transaction limit is reached."""


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_utc_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a non-empty string")
    text = value.strip()
    if not text:
        raise ValueError("timestamp must not be empty")
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def decision_for_score(score: int) -> str:
    if not _is_int(score) or not (0 <= score <= MAX_RISK_SCORE):
        raise ValueError("score must be an integer between 0 and 100")
    return "reject" if score >= DECISION_THRESHOLD else "approve"


def apply_rule(
    conn: sqlite3.Connection,
    txn: dict,
    rules: list[dict] | None = None,
) -> tuple[int, list[str]]:
    amount_cents = txn.get("amount_cents")
    if not _is_int(amount_cents) or amount_cents < 0:
        raise ValueError("amount_cents must be a non-negative integer")

    if rules is None:
        rows = conn.execute(
            "SELECT rule_id, channel, min_amount_cents, max_amount_cents, risk_weight "
            "FROM rules WHERE active = 1 ORDER BY rule_id"
        ).fetchall()
        rules_to_check = [
            {
                "rule_id": row[0],
                "channel": row[1],
                "min_amount_cents": row[2],
                "max_amount_cents": row[3],
                "risk_weight": row[4],
            }
            for row in rows
        ]
    else:
        rules_to_check = rules

    channel = txn.get("channel")
    score = 0
    matched_rules: list[str] = []

    for rule in rules_to_check:
        rule_channel = rule["channel"]
        if rule_channel != "*" and rule_channel != channel:
            continue
        if rule["min_amount_cents"] <= amount_cents <= rule["max_amount_cents"]:
            score += rule["risk_weight"]
            matched_rules.append(rule["rule_id"])

    return score, sorted(matched_rules)


def aggregate_risk(
    conn: sqlite3.Connection,
    txn: dict,
    rules: list[dict] | None = None,
    window_hours: int = 24,
) -> dict:
    if not _is_int(window_hours) or window_hours <= 0:
        raise ValueError("window_hours must be a positive integer")

    base_score, matched_rules = apply_rule(conn, txn, rules)

    current_dt = _parse_utc_timestamp(txn.get("created_at"))
    window_start = current_dt - timedelta(hours=window_hours)

    rows = conn.execute(
        "SELECT amount_cents, device_id, merchant_id, created_at "
        "FROM transactions WHERE user_id = ? AND txn_id != ?",
        (txn["user_id"], txn["txn_id"]),
    ).fetchall()

    recent_txn_count = 0
    recent_amount_cents = 0
    distinct_devices_set: set = set()
    distinct_merchants_set: set = set()

    for row in rows:
        created_at = _parse_utc_timestamp(row[3])
        if not (window_start <= created_at <= current_dt):
            continue

        recent_txn_count += 1

        amount_cents = row[0]
        if amount_cents is not None:
            recent_amount_cents += amount_cents

        device_id = row[1]
        if device_id is not None and device_id != "":
            distinct_devices_set.add(device_id)

        merchant_id = row[2]
        if merchant_id is not None:
            distinct_merchants_set.add(merchant_id)

    distinct_devices = len(distinct_devices_set)
    distinct_merchants = len(distinct_merchants_set)

    feature_score = 0
    if recent_txn_count >= 10:
        feature_score += 20
    if distinct_devices >= 3:
        feature_score += 15
    if distinct_merchants >= 5:
        feature_score += 10
    if recent_amount_cents >= 5_000_000:
        feature_score += 15

    total_score = min(MAX_RISK_SCORE, base_score + feature_score)
    decision = decision_for_score(total_score)

    return {
        "base_score": base_score,
        "feature_score": feature_score,
        "total_score": total_score,
        "decision": decision,
        "matched_rules": matched_rules,
        "features": {
            "recent_txn_count": recent_txn_count,
            "distinct_devices": distinct_devices,
            "distinct_merchants": distinct_merchants,
            "recent_amount_cents": recent_amount_cents,
        },
    }


def insert_transaction(
    conn: sqlite3.Connection,
    txn: dict,
    status: str = "pending",
) -> str:
    required_fields = (
        "txn_id",
        "user_id",
        "amount_cents",
        "channel",
        "merchant_id",
        "created_at",
    )
    for field in required_fields:
        if txn.get(field) is None:
            raise ValueError(f"{field} is required")

    amount_cents = txn.get("amount_cents")
    if not _is_int(amount_cents) or amount_cents < 0:
        raise ValueError("amount_cents must be a non-negative integer")

    if status not in ("pending", "approved", "rejected"):
        raise ValueError("invalid status")

    try:
        conn.execute(
            "INSERT INTO transactions "
            "(txn_id, user_id, amount_cents, channel, merchant_id, "
            "device_id, ip_address, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                txn["txn_id"],
                txn["user_id"],
                amount_cents,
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
            raise DuplicateTransactionError(
                f"transaction {txn['txn_id']!r} already exists"
            ) from exc
        raise

    return txn["txn_id"]


def check_concurrency_limit(
    conn: sqlite3.Connection,
    user_id: int,
    max_concurrent: int = 3,
    txn: dict | None = None,
) -> bool:
    if not _is_int(max_concurrent) or max_concurrent < 0:
        raise ValueError("max_concurrent must be a non-negative integer")

    if conn.in_transaction:
        raise ValueError("connection must not already be in a transaction")

    try:
        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute(
            "SELECT COUNT(*) FROM transactions "
            "WHERE user_id = ? AND status = 'pending'",
            (user_id,),
        ).fetchone()
        pending_count = row[0] if row is not None else 0

        if pending_count >= max_concurrent:
            conn.execute("COMMIT")
            return False

        if txn is not None:
            insert_transaction(conn, txn, status="pending")

        conn.execute("COMMIT")
        return True
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise


def write_audit(
    conn: sqlite3.Connection,
    txn_id,
    user_id,
    rule_id,
    risk_score,
    decision,
    audit_version,
    created_at=None,
) -> int:
    if decision not in ("approve", "reject"):
        raise ValueError("decision must be 'approve' or 'reject'")

    if not _is_int(risk_score) or not (0 <= risk_score <= MAX_RISK_SCORE):
        raise ValueError("risk_score must be an integer between 0 and 100")

    if not _is_int(audit_version) or audit_version < 0:
        raise ValueError("audit_version must be a non-negative integer")

    if rule_id is not None and not isinstance(rule_id, str):
        raise ValueError("rule_id must be a string or None")

    row = conn.execute(
        "SELECT user_id FROM transactions WHERE txn_id = ?",
        (txn_id,),
    ).fetchone()
    if row is None:
        raise ValueError("transaction not found")
    if row[0] != user_id:
        raise ValueError("transaction does not belong to user")

    if created_at is None:
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    cursor = conn.execute(
        "INSERT INTO audit_logs "
        "(txn_id, user_id, rule_id, risk_score, decision, audit_version, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            txn_id,
            user_id,
            rule_id,
            risk_score,
            decision,
            audit_version,
            created_at,
        ),
    )
    audit_id = int(cursor.lastrowid)

    conn.execute(
        "UPDATE transactions SET audit_version = ? WHERE txn_id = ?",
        (audit_version, txn_id),
    )

    return audit_id


def default_audit_version(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) FROM rules WHERE active = 1"
    ).fetchone()
    if row is None or row[0] is None:
        return 0
    return int(row[0])


def process_transaction(
    conn: sqlite3.Connection,
    txn: dict,
    max_concurrent: int = 3,
    audit_version: int | None = None,
    window_hours: int = 24,
) -> dict:
    if audit_version is None:
        audit_version = default_audit_version(conn)

    admitted = check_concurrency_limit(
        conn,
        txn.get("user_id"),
        max_concurrent,
        txn=txn,
    )
    if not admitted:
        raise ConcurrencyLimitError("concurrency limit exceeded")

    result = aggregate_risk(conn, txn, rules=None, window_hours=window_hours)

    status = "approved" if result["decision"] == "approve" else "rejected"
    conn.execute(
        "UPDATE transactions SET status = ? WHERE txn_id = ?",
        (status, txn["txn_id"]),
    )

    matched_rules = result["matched_rules"]
    rule_id = ",".join(matched_rules) if matched_rules else None

    audit_id = write_audit(
        conn,
        txn["txn_id"],
        txn["user_id"],
        rule_id,
        risk_score=result["total_score"],
        decision=result["decision"],
        audit_version=audit_version,
        created_at=txn["created_at"],
    )

    return {
        "txn_id": txn["txn_id"],
        "status": status,
        "decision": result["decision"],
        "base_score": result["base_score"],
        "feature_score": result["feature_score"],
        "total_score": result["total_score"],
        "matched_rules": matched_rules,
        "features": result["features"],
        "audit_id": audit_id,
        "audit_version": audit_version,
    }
