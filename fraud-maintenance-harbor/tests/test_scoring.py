"""Six graded scenarios (10 points each, 60 total) for the reference engine."""
from __future__ import annotations

import threading

from tests import dbutil


def _run_concurrent_checks(engine, db_path, user_id, max_concurrent, count, start_index=0):
    barrier = threading.Barrier(count)
    results = [None] * count

    def worker(index):
        conn = dbutil.connect(db_path)
        try:
            barrier.wait(timeout=10)
            txn = dbutil.make_txn(
                txn_id=f"TXN-T-{start_index + index}",
                user_id=user_id,
                amount_cents=1000,
            )
            ok = engine.check_concurrency_limit(
                conn, user_id, max_concurrent=max_concurrent, txn=txn
            )
            results[index] = (txn["txn_id"], ok)
        finally:
            conn.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert all(not thread.is_alive() for thread in threads), "worker thread hung"
    assert all(result is not None for result in results), "worker thread failed"
    return results


def test_rule_threshold_boundaries():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_rule(conn, "R-A", channel="card", min_amount_cents=10000,
                           max_amount_cents=20000, risk_weight=20)
        dbutil.insert_rule(conn, "R-B", channel="*", min_amount_cents=20000,
                           max_amount_cents=50000, risk_weight=30)
        dbutil.insert_rule(conn, "R-C", channel="card", min_amount_cents=0,
                           max_amount_cents=999999, risk_weight=50, active=0)
        dbutil.insert_rule(conn, "R-D", channel="wallet", min_amount_cents=0,
                           max_amount_cents=100000, risk_weight=10)

        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=9999, channel="card")) == (0, [])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=10000, channel="card")) == (20, ["R-A"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=20000, channel="card")) == (50, ["R-A", "R-B"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=20001, channel="card")) == (30, ["R-B"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=10000, channel="wallet")) == (10, ["R-D"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=10000, channel="transfer")) == (0, [])

        # Round 1 evolution: threshold/weight changes come from the rules table only.
        conn.execute(
            "UPDATE rules SET min_amount_cents = 5000, risk_weight = 25, version = 2 "
            "WHERE rule_id = 'R-A'"
        )
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=10000, channel="card")) == (25, ["R-A"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=4999, channel="card")) == (0, [])

        explicit = [{
            "rule_id": "X", "channel": "*", "min_amount_cents": 0,
            "max_amount_cents": 10, "risk_weight": 7,
        }]
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=10), rules=explicit) == (7, ["X"])
        assert engine.apply_rule(conn, dbutil.make_txn(amount_cents=11), rules=explicit) == (0, [])

        for bad in (-1, True, 1.5, "100", None):
            try:
                engine.apply_rule(conn, {"amount_cents": bad, "channel": "card"})
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for amount_cents={bad!r}")

        assert engine.decision_for_score(0) == "approve"
        assert engine.decision_for_score(59) == "approve"
        assert engine.decision_for_score(60) == "reject"
        assert engine.decision_for_score(100) == "reject"
        for bad in (-1, 101, True, 60.0, "60", None):
            try:
                engine.decision_for_score(bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for score={bad!r}")


def test_aggregate_related_features():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_user(conn, 2)
        dbutil.insert_user(conn, 3)
        dbutil.insert_user(conn, 4)
        dbutil.insert_rule(conn, "R-BASE", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=10)

        # User 1: 10 history txns in window, 3 devices, 5 merchants, 6,000,000 cents.
        devices = ["D-1"] * 6 + ["D-2"] * 2 + ["D-3"] * 2
        for i in range(10):
            dbutil.insert_txn_row(conn, dbutil.make_txn(
                txn_id=f"HIST-{i:02d}", user_id=1, amount_cents=600000,
                device_id=devices[i], merchant_id=f"M-{i % 5 + 1}",
                created_at=dbutil.ts(hours=-2),
            ))
        # Outside the 24h window: must not contribute.
        dbutil.insert_txn_row(conn, dbutil.make_txn(
            txn_id="OLD-1", user_id=1, amount_cents=9_000_000,
            device_id="D-OLD", merchant_id="M-OLD",
            created_at=dbutil.ts(hours=-24, seconds=-1),
        ))
        # Current txn is already stored: must be excluded by txn_id.
        current = dbutil.make_txn(
            txn_id="TXN-CUR", user_id=1, amount_cents=9000,
            device_id="D-CUR", merchant_id="M-CUR",
        )
        dbutil.insert_txn_row(conn, current, status="pending")

        result = engine.aggregate_risk(conn, current)
        assert result["base_score"] == 10
        assert result["feature_score"] == 60
        assert result["total_score"] == 70
        assert result["decision"] == "reject"
        assert result["matched_rules"] == ["R-BASE"]
        assert result["features"] == {
            "recent_txn_count": 10,
            "distinct_devices": 3,
            "distinct_merchants": 5,
            "recent_amount_cents": 6_000_000,
        }

        # User 2: 8 txns, 4 devices, 6 merchants, 800,000 cents -> only 15 + 10.
        for i in range(8):
            dbutil.insert_txn_row(conn, dbutil.make_txn(
                txn_id=f"U2-{i:02d}", user_id=2, amount_cents=100000,
                device_id=f"D-{i % 4 + 1}", merchant_id=f"M-{i % 6 + 1}",
                created_at=dbutil.ts(hours=-1),
            ))
        result2 = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="TXN-U2", user_id=2))
        assert result2["features"] == {
            "recent_txn_count": 8,
            "distinct_devices": 4,
            "distinct_merchants": 6,
            "recent_amount_cents": 800000,
        }
        assert result2["base_score"] == 10
        assert result2["feature_score"] == 25
        assert result2["total_score"] == 35
        assert result2["decision"] == "approve"

        # User 3: exactly 24h old is included, 24h + 1s old is excluded.
        dbutil.insert_txn_row(conn, dbutil.make_txn(
            txn_id="U3-IN", user_id=3, amount_cents=100, device_id="D-1",
            merchant_id="M-1", created_at=dbutil.ts(hours=-24),
        ))
        dbutil.insert_txn_row(conn, dbutil.make_txn(
            txn_id="U3-OUT", user_id=3, amount_cents=200, device_id="D-2",
            merchant_id="M-2", created_at=dbutil.ts(hours=-24, seconds=-1),
        ))
        result3 = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="TXN-U3", user_id=3))
        assert result3["features"] == {
            "recent_txn_count": 1,
            "distinct_devices": 1,
            "distinct_merchants": 1,
            "recent_amount_cents": 100,
        }
        assert result3["feature_score"] == 0

        # User 4: NULL / empty device ids do not count as distinct devices.
        for i, device in enumerate((None, "", "D-1", "D-1")):
            dbutil.insert_txn_row(conn, dbutil.make_txn(
                txn_id=f"U4-{i}", user_id=4, amount_cents=1, device_id=device,
                merchant_id="M-1", created_at=dbutil.ts(hours=-1),
            ))
        result4 = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="TXN-U4", user_id=4))
        assert result4["features"]["recent_txn_count"] == 4
        assert result4["features"]["distinct_devices"] == 1
        assert result4["features"]["distinct_merchants"] == 1
        assert result4["features"]["recent_amount_cents"] == 4

        # Naive timestamp is treated as UTC and still works.
        naive = engine.aggregate_risk(conn, dbutil.make_txn(
            txn_id="TXN-NAIVE", user_id=3, created_at="2026-01-01T12:00:00",
        ))
        assert naive["features"]["recent_txn_count"] == 1

        # Amount feature threshold is inclusive at exactly 5,000,000 cents.
        dbutil.insert_user(conn, 5)
        dbutil.insert_txn_row(conn, dbutil.make_txn(
            txn_id="U5-BOUNDARY", user_id=5, amount_cents=5_000_000,
            device_id=None, merchant_id="M-1", created_at=dbutil.ts(hours=-1),
        ))
        result5 = engine.aggregate_risk(conn, dbutil.make_txn(txn_id="TXN-U5", user_id=5))
        assert result5["features"]["recent_amount_cents"] == 5_000_000
        assert result5["feature_score"] == 15
        assert result5["total_score"] == 25

        # Explicit rules argument is forwarded instead of reading the DB.
        explicit_rules = [{
            "rule_id": "ONLY", "channel": "*", "min_amount_cents": 0,
            "max_amount_cents": dbutil.MAX_AMOUNT, "risk_weight": 42,
        }]
        explicit_result = engine.aggregate_risk(conn, current, rules=explicit_rules)
        assert explicit_result["base_score"] == 42
        assert explicit_result["matched_rules"] == ["ONLY"]
        assert explicit_result["feature_score"] == 60

        # process_transaction forwards window_hours (1h window drops the -24h row).
        windowed = engine.process_transaction(
            conn, dbutil.make_txn(txn_id="TXN-WIN", user_id=3), window_hours=1
        )
        assert windowed["features"]["recent_txn_count"] == 0
        assert windowed["total_score"] == 10

        # Total score is capped at 100 even when rule + features exceed it.
        dbutil.insert_rule(conn, "R-HIGH", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=95)
        capped = engine.aggregate_risk(conn, current)
        assert capped["base_score"] == 105
        assert capped["feature_score"] == 60
        assert capped["total_score"] == 100
        assert capped["decision"] == "reject"

        for bad_window in (0, -1, True, 1.5, "24"):
            try:
                engine.aggregate_risk(conn, current, window_hours=bad_window)
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for window_hours={bad_window!r}")
        for bad_ts in ("", "not-a-time", None):
            try:
                engine.aggregate_risk(conn, dbutil.make_txn(
                    txn_id="BAD-TS", user_id=4, created_at=bad_ts))
            except (ValueError, TypeError):
                pass
            else:
                raise AssertionError(f"expected ValueError for created_at={bad_ts!r}")


def test_empty_user_zero_history():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=10)
        txn = dbutil.make_txn(txn_id="TXN-EMPTY", user_id=1, amount_cents=12345)

        result = engine.aggregate_risk(conn, txn)
        assert result["base_score"] == 10
        assert result["feature_score"] == 0
        assert result["total_score"] == 10
        assert result["decision"] == "approve"
        assert result["matched_rules"] == ["R1"]
        assert result["features"] == {
            "recent_txn_count": 0,
            "distinct_devices": 0,
            "distinct_merchants": 0,
            "recent_amount_cents": 0,
        }
        assert engine.apply_rule(conn, txn) == (10, ["R1"])

        out = engine.process_transaction(conn, txn)
        assert out["status"] == "approved"
        assert out["decision"] == "approve"
        assert out["total_score"] == 10
        assert out["audit_version"] == 1
        row = conn.execute(
            "SELECT status, audit_version FROM transactions WHERE txn_id = ?",
            ("TXN-EMPTY",),
        ).fetchone()
        assert row["status"] == "approved"
        assert row["audit_version"] == 1


def test_duplicate_txn_id_rejected():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_rule(conn, "R1", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=10)
        txn = dbutil.make_txn(
            txn_id="TXN-DUP", user_id=1, amount_cents=1500, channel="wallet",
            merchant_id="M-DUP", device_id="DEV-DUP", ip_address="10.9.9.9",
        )

        assert engine.insert_transaction(conn, txn) == "TXN-DUP"
        stored = conn.execute(
            "SELECT amount_cents, channel, merchant_id, device_id, ip_address, status "
            "FROM transactions WHERE txn_id = 'TXN-DUP'"
        ).fetchone()
        assert stored["amount_cents"] == 1500
        assert stored["channel"] == "wallet"
        assert stored["merchant_id"] == "M-DUP"
        assert stored["device_id"] == "DEV-DUP"
        assert stored["ip_address"] == "10.9.9.9"
        assert stored["status"] == "pending"
        try:
            engine.insert_transaction(conn, txn)
        except engine.DuplicateTransactionError:
            pass
        else:
            raise AssertionError("duplicate insert must raise DuplicateTransactionError")
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE txn_id = 'TXN-DUP'"
        ).fetchone()[0] == 1

        conn.execute("DELETE FROM transactions")
        first = engine.process_transaction(conn, txn)
        assert first["audit_id"] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 1
        try:
            engine.process_transaction(conn, txn)
        except engine.DuplicateTransactionError:
            pass
        else:
            raise AssertionError("duplicate process must raise DuplicateTransactionError")
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 1

        try:
            engine.insert_transaction(conn, {"txn_id": "X"})
        except ValueError:
            pass
        else:
            raise AssertionError("missing fields must raise ValueError")
        for bad_txn in (
            dbutil.make_txn(txn_id="TXN-NEG", amount_cents=-5),
            dbutil.make_txn(txn_id="TXN-NONE", amount_cents=None),
        ):
            try:
                engine.insert_transaction(conn, bad_txn)
            except ValueError:
                pass
            else:
                raise AssertionError("bad amount must raise ValueError")
        try:
            engine.insert_transaction(conn, dbutil.make_txn(txn_id="TXN-STATUS"), status="bogus")
        except ValueError:
            pass
        else:
            raise AssertionError("bad status must raise ValueError")


def test_concurrent_same_user_cap():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, db_path):
        dbutil.insert_user(conn, 1)
        dbutil.insert_user(conn, 2)

        assert engine.check_concurrency_limit(
            conn, 1, max_concurrent=0, txn=dbutil.make_txn(txn_id="TXN-ZERO")
        ) is False
        assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0

        results = _run_concurrent_checks(engine, db_path, user_id=1,
                                         max_concurrent=3, count=8)
        admitted = [txn_id for txn_id, ok in results if ok]
        rejected = [txn_id for txn_id, ok in results if not ok]
        assert len(admitted) == 3
        assert len(rejected) == 5
        rows = conn.execute(
            "SELECT txn_id, status FROM transactions WHERE user_id = 1"
        ).fetchall()
        assert len(rows) == 3
        assert sorted(row["txn_id"] for row in rows) == sorted(admitted)
        assert all(row["status"] == "pending" for row in rows)

        results2 = _run_concurrent_checks(engine, db_path, user_id=2,
                                          max_concurrent=2, count=5, start_index=100)
        admitted2 = [txn_id for txn_id, ok in results2 if ok]
        assert len(admitted2) == 2
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id = 2 AND status = 'pending'"
        ).fetchone()[0] == 2

        # Cap counts already persisted pending rows.
        assert engine.check_concurrency_limit(
            conn, 1, max_concurrent=3, txn=dbutil.make_txn(txn_id="TXN-EXTRA", user_id=1)
        ) is False
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE txn_id = 'TXN-EXTRA'"
        ).fetchone()[0] == 0
        # Default max_concurrent is 3 for both admission APIs.
        assert engine.check_concurrency_limit(conn, 1) is False
        try:
            engine.process_transaction(
                conn, dbutil.make_txn(txn_id="TXN-DEFCAP", user_id=1)
            )
        except engine.ConcurrencyLimitError:
            pass
        else:
            raise AssertionError("default cap must reject the 4th pending txn")
        assert conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE txn_id = 'TXN-DEFCAP'"
        ).fetchone()[0] == 0

        for bad in (-1, True, 1.5, "3"):
            try:
                engine.check_concurrency_limit(conn, 1, max_concurrent=bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for max_concurrent={bad!r}")
        conn.execute("BEGIN IMMEDIATE")
        try:
            try:
                engine.check_concurrency_limit(conn, 1, max_concurrent=3)
            except ValueError:
                pass
            else:
                raise AssertionError("in-transaction connection must raise ValueError")
        finally:
            conn.execute("ROLLBACK")


def test_audit_trace_fields():
    engine = dbutil.load_engine()
    with dbutil.fresh_db() as (conn, _):
        dbutil.insert_user(conn, 1)
        dbutil.insert_user(conn, 2)
        dbutil.insert_user(conn, 3)
        dbutil.insert_rule(conn, "R-REJECT", channel="*", min_amount_cents=0,
                           max_amount_cents=dbutil.MAX_AMOUNT, risk_weight=70, version=3)

        txn = dbutil.make_txn(txn_id="TXN-AUD", user_id=1, amount_cents=5000,
                              created_at=dbutil.ts(hours=-1))
        out = engine.process_transaction(conn, txn)
        assert out["decision"] == "reject"
        assert out["status"] == "rejected"
        assert out["total_score"] == 70
        assert out["audit_version"] == 3
        assert isinstance(out["audit_id"], int) and out["audit_id"] >= 1
        audit = conn.execute("SELECT * FROM audit_logs WHERE txn_id = 'TXN-AUD'").fetchone()
        assert audit["audit_id"] == out["audit_id"]
        assert audit["user_id"] == 1
        assert audit["rule_id"] == "R-REJECT"
        assert audit["risk_score"] == 70
        assert audit["decision"] == "reject"
        assert audit["audit_version"] == 3
        assert audit["created_at"] == txn["created_at"]
        txn_row = conn.execute(
            "SELECT status, audit_version FROM transactions WHERE txn_id = 'TXN-AUD'"
        ).fetchone()
        assert txn_row["status"] == "rejected"
        assert txn_row["audit_version"] == 3

        # write_audit explicit fields and default timestamp.
        engine.insert_transaction(conn, dbutil.make_txn(txn_id="TXN-AUD-2", user_id=2))
        audit_id2 = engine.write_audit(
            conn, "TXN-AUD-2", 2, None, 59, "approve", 7,
            created_at="2026-01-01T00:00:00Z",
        )
        assert audit_id2 == 2
        row2 = conn.execute("SELECT * FROM audit_logs WHERE audit_id = ?", (audit_id2,)).fetchone()
        assert row2["rule_id"] is None
        assert row2["risk_score"] == 59
        assert row2["decision"] == "approve"
        assert row2["audit_version"] == 7
        assert row2["created_at"] == "2026-01-01T00:00:00Z"
        assert conn.execute(
            "SELECT audit_version FROM transactions WHERE txn_id = 'TXN-AUD-2'"
        ).fetchone()[0] == 7

        engine.insert_transaction(conn, dbutil.make_txn(txn_id="TXN-AUD-3", user_id=2))
        audit_id3 = engine.write_audit(conn, "TXN-AUD-3", 2, "R-Z", 10, "approve", 0)
        row3 = conn.execute("SELECT * FROM audit_logs WHERE audit_id = ?", (audit_id3,)).fetchone()
        assert row3["created_at"].endswith("Z")
        assert row3["audit_version"] == 0

        # Valid risk_score boundaries 0 and 100 are accepted.
        engine.insert_transaction(conn, dbutil.make_txn(txn_id="TXN-SCORE-0", user_id=2))
        audit_id0 = engine.write_audit(conn, "TXN-SCORE-0", 2, None, 0, "approve", 0)
        assert conn.execute(
            "SELECT risk_score FROM audit_logs WHERE audit_id = ?", (audit_id0,)
        ).fetchone()[0] == 0
        engine.insert_transaction(conn, dbutil.make_txn(txn_id="TXN-SCORE-100", user_id=2))
        audit_id100 = engine.write_audit(conn, "TXN-SCORE-100", 2, None, 100, "reject", 0)
        assert conn.execute(
            "SELECT risk_score FROM audit_logs WHERE audit_id = ?", (audit_id100,)
        ).fetchone()[0] == 100

        for args, kwargs in (
            (("TXN-AUD-2", 2, None, 10, "maybe", 1), {}),
            (("TXN-AUD-2", 2, None, -1, "approve", 1), {}),
            (("TXN-AUD-2", 2, None, 101, "approve", 1), {}),
            (("TXN-AUD-2", 2, None, True, "approve", 1), {}),
            (("TXN-AUD-2", 2, None, 60.0, "approve", 1), {}),
            (("TXN-AUD-2", 2, None, 10, "approve", -1), {}),
            (("TXN-AUD-2", 2, None, 10, "approve", True), {}),
            (("TXN-AUD-2", 2, 123, 10, "approve", 1), {}),
            (("NOPE", 2, None, 10, "approve", 1), {}),
            (("TXN-AUD-2", 1, None, 10, "approve", 1), {}),
        ):
            try:
                engine.write_audit(conn, *args, **kwargs)
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for write_audit{args!r}")

        # Decision boundary through process_transaction: 59 approve, 60 reject.
        conn.execute("UPDATE rules SET risk_weight = 59, version = 4 WHERE rule_id = 'R-REJECT'")
        out59 = engine.process_transaction(conn, dbutil.make_txn(txn_id="TXN-59", user_id=3))
        assert out59["decision"] == "approve"
        assert out59["status"] == "approved"
        assert out59["total_score"] == 59
        assert out59["audit_version"] == 4
        conn.execute("UPDATE rules SET risk_weight = 60, version = 5 WHERE rule_id = 'R-REJECT'")
        out60 = engine.process_transaction(conn, dbutil.make_txn(txn_id="TXN-60", user_id=3))
        assert out60["decision"] == "reject"
        assert out60["status"] == "rejected"
        assert out60["total_score"] == 60
        assert out60["audit_version"] == 5
        assert conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE txn_id IN ('TXN-59', 'TXN-60')"
        ).fetchone()[0] == 2

        # Concurrency cap rejection type and no audit row for rejected admission.
        try:
            engine.process_transaction(
                conn, dbutil.make_txn(txn_id="TXN-CAP", user_id=3), max_concurrent=0
            )
        except engine.ConcurrencyLimitError:
            pass
        else:
            raise AssertionError("expected ConcurrencyLimitError")
        assert conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE txn_id = 'TXN-CAP'"
        ).fetchone()[0] == 0

        assert engine.default_audit_version(conn) == 5
        conn.execute("UPDATE rules SET active = 0")
        assert engine.default_audit_version(conn) == 0

        # No active rules: score 0, approve, audit rule_id is None.
        dbutil.insert_user(conn, 4)
        no_rule = engine.process_transaction(
            conn, dbutil.make_txn(txn_id="TXN-NORULE", user_id=4, created_at=dbutil.ts(hours=-1))
        )
        assert no_rule["matched_rules"] == []
        assert no_rule["total_score"] == 0
        assert no_rule["decision"] == "approve"
        assert no_rule["status"] == "approved"
        assert no_rule["audit_version"] == 0
        no_rule_audit = conn.execute(
            "SELECT * FROM audit_logs WHERE txn_id = 'TXN-NORULE'"
        ).fetchone()
        assert no_rule_audit["rule_id"] is None
        assert no_rule_audit["risk_score"] == 0
