"""判分测试：对 solution/src 提交物执行 7 项功能 / 并发 / 对账判分。

提交物目录由环境变量 SUBMISSION_SRC 指定，默认为 solution/src。
空提交（目录为空或缺文件）时全部用例失败，由 grading/run.sh 输出 FAIL 且退出码 1。
数据库连接串由 DATABASE_URL 指定（默认指向 docker-compose 映射端口 55433）。
"""

from __future__ import annotations

import importlib
import os
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import psycopg2
import pytest

DEFAULT_DSN = "postgresql://clearing:clearing@127.0.0.1:55433/clearing"
PACKAGE_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_MODULES = (
    "config",
    "txn_lock",
    "clearing_service",
    "settlement_service",
    "recon_service",
)


def _dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DSN)


def _submission_src() -> Path:
    raw = os.environ.get("SUBMISSION_SRC")
    if raw:
        return Path(raw).resolve()
    return (PACKAGE_ROOT / "solution" / "src").resolve()


@pytest.fixture(scope="session")
def submission():
    os.environ["DATABASE_URL"] = _dsn()
    src = _submission_src()
    missing = [name for name in REQUIRED_MODULES if not (src / f"{name}.py").is_file()]
    if missing:
        pytest.fail(f"submission incomplete at {src}: missing {missing}")
    src_str = str(src)
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    for name in REQUIRED_MODULES:
        sys.modules.pop(name, None)
    config = importlib.import_module("config")
    txn_lock = importlib.import_module("txn_lock")
    clearing_service = importlib.import_module("clearing_service")
    settlement_service = importlib.import_module("settlement_service")
    recon_service = importlib.import_module("recon_service")
    return SimpleNamespace(
        src=src,
        config=config,
        txn_lock=txn_lock,
        clearing_service=clearing_service,
        settlement_service=settlement_service,
        recon_service=recon_service,
    )


@pytest.fixture()
def db():
    conn = psycopg2.connect(_dsn())
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE reconciliation_alerts, settlement_records, "
                "clearing_records, orders, accounts RESTART IDENTITY CASCADE"
            )
        yield conn
    finally:
        conn.close()


def _seed(db, accounts, orders):
    with db.cursor() as cur:
        for account_id, owner_name in accounts:
            cur.execute(
                "INSERT INTO accounts (account_id, owner_name) VALUES (%s, %s)",
                (account_id, owner_name),
            )
        for order_id, account_id, amount_cents in orders:
            cur.execute(
                "INSERT INTO orders (order_id, account_id, amount_cents) VALUES (%s, %s, %s)",
                (order_id, account_id, amount_cents),
            )


def _query(db, sql, params=()):
    with db.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _scalar(db, sql, params=()):
    rows = _query(db, sql, params)
    return rows[0][0]


def _clearing_id(db, order_id):
    return _scalar(
        db, "SELECT clearing_id FROM clearing_records WHERE order_id = %s", (order_id,)
    )


# 1. 清分：生成清分记录、按账户汇总、订单状态置为 cleared
def test_clearing_creates_records_and_marks_orders_cleared(submission, db):
    _seed(
        db,
        [("ACC-1", "虚构商户1"), ("ACC-2", "虚构商户2")],
        [
            ("ORD-1", "ACC-1", 1000),
            ("ORD-2", "ACC-1", 2500),
            ("ORD-3", "ACC-2", 700),
        ],
    )
    result = submission.clearing_service.clear_pending_orders()
    assert result["orders_cleared"] == 3
    assert result["total_cents"] == 4200
    assert result["accounts"] == {
        "ACC-1": {"orders": 2, "amount_cents": 3500},
        "ACC-2": {"orders": 1, "amount_cents": 700},
    }
    rows = _query(
        db,
        "SELECT order_id, account_id, amount_cents, status FROM clearing_records ORDER BY order_id",
    )
    assert rows == [
        ("ORD-1", "ACC-1", 1000, "pending"),
        ("ORD-2", "ACC-1", 2500, "pending"),
        ("ORD-3", "ACC-2", 700, "pending"),
    ]
    orders = _query(db, "SELECT order_id, status FROM orders ORDER BY order_id")
    assert orders == [("ORD-1", "cleared"), ("ORD-2", "cleared"), ("ORD-3", "cleared")]


# 2. 清分幂等 + 批次上限：重复执行不重复写记录，batch_size 生效
def test_clearing_is_idempotent_and_respects_batch_limit(submission, db):
    orders = [(f"ORD-{i}", "ACC-1", 100 * i) for i in range(1, 6)]
    _seed(db, [("ACC-1", "虚构商户1")], orders)

    first = submission.clearing_service.clear_pending_orders(batch_size=2)
    second = submission.clearing_service.clear_pending_orders(batch_size=2)
    third = submission.clearing_service.clear_pending_orders(batch_size=2)
    fourth = submission.clearing_service.clear_pending_orders(batch_size=2)

    assert first["orders_cleared"] == 2
    assert second["orders_cleared"] == 2
    assert third["orders_cleared"] == 1
    assert fourth == {"orders_cleared": 0, "total_cents": 0, "accounts": {}}

    count, total, distinct_orders = _query(
        db,
        "SELECT count(*), COALESCE(sum(amount_cents), 0), count(DISTINCT order_id) "
        "FROM clearing_records",
    )[0]
    assert count == 5
    assert distinct_orders == 5
    assert total == 1500
    pending_orders = _scalar(
        db, "SELECT count(*) FROM orders WHERE status <> 'cleared'"
    )
    assert pending_orders == 0
    with pytest.raises(ValueError):
        submission.clearing_service.clear_pending_orders(batch_size=0)
    with pytest.raises(ValueError):
        submission.clearing_service.clear_pending_orders(batch_size=-1)


# 3. 结算：写入结算记录、更新清分状态、余额按结算金额入账
def test_settlement_credits_balance_and_marks_clearing_settled(submission, db):
    _seed(
        db,
        [("ACC-1", "虚构商户1")],
        [("ORD-1", "ACC-1", 1200), ("ORD-2", "ACC-1", 2300)],
    )
    submission.clearing_service.clear_pending_orders()
    cid1 = _clearing_id(db, "ORD-1")
    cid2 = _clearing_id(db, "ORD-2")

    result = submission.settlement_service.settle_clearing(cid1, "idem-101")
    assert result["clearing_id"] == cid1
    assert result["account_id"] == "ACC-1"
    assert result["amount_cents"] == 1200

    assert _scalar(db, "SELECT status FROM clearing_records WHERE clearing_id = %s", (cid1,)) == "settled"
    assert _scalar(db, "SELECT status FROM clearing_records WHERE clearing_id = %s", (cid2,)) == "pending"
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-1'") == 1200
    settle_row = _query(
        db,
        "SELECT clearing_id, account_id, amount_cents, idempotency_key "
        "FROM settlement_records WHERE clearing_id = %s",
        (cid1,),
    )
    assert settle_row == [(cid1, "ACC-1", 1200, "idem-101")]

    submission.settlement_service.settle_clearing(cid2, "idem-102")
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-1'") == 3500
    assert _scalar(db, "SELECT count(*) FROM settlement_records") == 2


# 4. 重复结算拒发：同 clearing 同 key / 同 clearing 异 key / 同 key 异 clearing
def test_duplicate_settlement_request_rejected(submission, db):
    _seed(
        db,
        [("ACC-1", "虚构商户1")],
        [("ORD-1", "ACC-1", 4000), ("ORD-2", "ACC-1", 900)],
    )
    submission.clearing_service.clear_pending_orders()
    cid1 = _clearing_id(db, "ORD-1")
    cid2 = _clearing_id(db, "ORD-2")
    duplicate_error = submission.txn_lock.DuplicateSettlementError

    submission.settlement_service.settle_clearing(cid1, "idem-A")
    with pytest.raises(duplicate_error):
        submission.settlement_service.settle_clearing(cid1, "idem-A")
    with pytest.raises(duplicate_error):
        submission.settlement_service.settle_clearing(cid1, "idem-B")
    with pytest.raises(duplicate_error):
        submission.settlement_service.settle_clearing(cid2, "idem-A")

    assert _scalar(db, "SELECT count(*) FROM settlement_records") == 1
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-1'") == 4000
    assert _scalar(db, "SELECT status FROM clearing_records WHERE clearing_id = %s", (cid2,)) == "pending"

    # 参数校验：非法 clearing_id / 空幂等键均拒绝
    with pytest.raises(ValueError):
        submission.settlement_service.settle_clearing(0, "idem-invalid")
    with pytest.raises(ValueError):
        submission.settlement_service.settle_clearing("1", "idem-invalid")
    with pytest.raises(ValueError):
        submission.settlement_service.settle_clearing(cid2, "")
    with pytest.raises(ValueError):
        submission.settlement_service.settle_clearing(cid2, "   ")

    # 行锁辅助：按 account_id 排序加锁，未知账户必须抛出 LookupError
    conn = submission.txn_lock.connect()
    try:
        with conn:
            with conn.cursor() as cur:
                with pytest.raises(LookupError):
                    submission.txn_lock.lock_accounts(cur, ["ACC-GHOST"])
    finally:
        conn.close()


# 5. 并发结算同一清分记录：仅一个事务成功，其余被拒，余额只入账一次
def test_concurrent_settlement_single_winner(submission, db):
    _seed(db, [("ACC-1", "虚构商户1")], [("ORD-1", "ACC-1", 5000)])
    submission.clearing_service.clear_pending_orders()
    cid = _clearing_id(db, "ORD-1")

    workers = 8
    barrier = threading.Barrier(workers)
    outcomes: list[tuple[str, str]] = []
    lock = threading.Lock()
    duplicate_error = submission.txn_lock.DuplicateSettlementError

    def worker(index: int) -> None:
        barrier.wait(timeout=10)
        try:
            submission.settlement_service.settle_clearing(cid, f"race-{index}")
            outcome = ("ok", "")
        except duplicate_error as exc:
            outcome = ("duplicate", str(exc))
        except Exception as exc:  # noqa: BLE001 - 判分需要记录所有异常
            outcome = ("error", repr(exc))
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert all(not thread.is_alive() for thread in threads), "settlement worker hung"

    assert len(outcomes) == workers
    oks = [o for o in outcomes if o[0] == "ok"]
    duplicates = [o for o in outcomes if o[0] == "duplicate"]
    errors = [o for o in outcomes if o[0] == "error"]
    assert errors == [], errors
    assert len(oks) == 1, outcomes
    assert len(duplicates) == workers - 1, outcomes
    assert _scalar(db, "SELECT count(*) FROM settlement_records") == 1
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-1'") == 5000
    assert _scalar(db, "SELECT status FROM clearing_records WHERE clearing_id = %s", (cid,)) == "settled"

    # 行锁等待超时：外部事务持有清分记录行锁，短 lock_timeout 下必须抛 LockTimeoutError
    _seed(db, [("ACC-2", "虚构商户2")], [("ORD-2", "ACC-2", 600)])
    submission.clearing_service.clear_pending_orders()
    cid2 = _clearing_id(db, "ORD-2")
    base_settings = submission.config.load_settings()
    short_settings = replace(base_settings, txn_lock_timeout_ms=250)
    blocker = submission.txn_lock.connect()
    blocker.autocommit = False
    with blocker.cursor() as cur:
        cur.execute(
            "SELECT clearing_id FROM clearing_records WHERE clearing_id = %s FOR UPDATE",
            (cid2,),
        )

    timeout_outcome: list[str] = []

    def timeout_worker() -> None:
        try:
            submission.settlement_service.settle_clearing(
                cid2, "lock-timeout-key", settings=short_settings
            )
            timeout_outcome.append("ok")
        except submission.txn_lock.LockTimeoutError:
            timeout_outcome.append("lock_timeout")
        except Exception as exc:  # noqa: BLE001
            timeout_outcome.append(repr(exc))

    timeout_thread = threading.Thread(target=timeout_worker)
    timeout_thread.start()
    time.sleep(0.8)
    blocker.rollback()
    blocker.close()
    timeout_thread.join(timeout=15)
    assert not timeout_thread.is_alive(), "lock timeout worker hung"
    assert timeout_outcome == ["lock_timeout"], timeout_outcome
    assert _scalar(
        db, "SELECT count(*) FROM settlement_records WHERE clearing_id = %s", (cid2,)
    ) == 0
    assert _scalar(db, "SELECT balance_cents FROM accounts WHERE account_id = 'ACC-2'") == 0


# 6. 并发清分同一账户：多 worker 无重复记录、无遗漏、无死锁错误
def test_concurrent_clearing_same_account_no_duplicates(submission, db):
    _seed(
        db,
        [("ACC-1", "虚构商户1")],
        [(f"ORD-{i:02d}", "ACC-1", 100) for i in range(1, 13)],
    )

    workers = 4
    barrier = threading.Barrier(workers)
    errors: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        barrier.wait(timeout=10)
        try:
            for _ in range(12):
                result = submission.clearing_service.clear_pending_orders(batch_size=3)
                if result["orders_cleared"] == 0:
                    break
        except Exception as exc:  # noqa: BLE001
            with lock:
                errors.append(repr(exc))

    threads = [threading.Thread(target=worker) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert all(not thread.is_alive() for thread in threads), "clearing worker hung"

    # 收尾再清一次，确保没有遗漏（也可能是前面某 worker 正常退出）
    submission.clearing_service.clear_pending_orders(batch_size=50)
    assert errors == [], errors
    assert _scalar(db, "SELECT count(*) FROM clearing_records") == 12
    assert _scalar(db, "SELECT count(DISTINCT order_id) FROM clearing_records") == 12
    assert _scalar(db, "SELECT COALESCE(sum(amount_cents), 0) FROM clearing_records") == 1200
    assert _scalar(db, "SELECT count(*) FROM orders WHERE status = 'cleared'") == 12


# 7. 对账：健康账无告警；缺结算/金额不符/孤儿结算/余额不符四类差异均告警
def test_reconciliation_reports_all_difference_kinds(submission, db):
    _seed(
        db,
        [
            ("ACC-HEALTHY", "健康账"),
            ("ACC-MISSING", "缺结算"),
            ("ACC-MISMATCH", "金额不符"),
            ("ACC-ORPHAN", "孤儿结算"),
            ("ACC-BALANCE", "余额不符"),
        ],
        [
            ("ORD-H", "ACC-HEALTHY", 3000),
            ("ORD-MISS", "ACC-MISSING", 700),
            ("ORD-MIS", "ACC-MISMATCH", 1000),
            ("ORD-ORP", "ACC-ORPHAN", 900),
            ("ORD-BAL", "ACC-BALANCE", 2000),
        ],
    )
    submission.clearing_service.clear_pending_orders()
    for order_id, key in [("ORD-H", "k-h"), ("ORD-MIS", "k-mis"), ("ORD-ORP", "k-orp"), ("ORD-BAL", "k-bal")]:
        submission.settlement_service.settle_clearing(_clearing_id(db, order_id), key)

    # 1) 缺结算：清分记录标记 settled 但没有 settlement 记录
    with db.cursor() as cur:
        cur.execute(
            "UPDATE clearing_records SET status = 'settled' WHERE order_id = 'ORD-MISS'"
        )
        # 2) 金额不符：清分金额 1200 != 结算金额 1000
        cur.execute(
            "UPDATE clearing_records SET amount_cents = 1200 WHERE order_id = 'ORD-MIS'"
        )
        # 3) 孤儿结算：有结算记录但清分状态回退为 pending
        cur.execute(
            "UPDATE clearing_records SET status = 'pending' WHERE order_id = 'ORD-ORP'"
        )
        # 4) 余额不符：账户余额 2500 != 结算合计 2000
        cur.execute(
            "UPDATE accounts SET balance_cents = 2500 WHERE account_id = 'ACC-BALANCE'"
        )

    alerts = submission.recon_service.reconcile()
    observed = {
        (a["account_id"], a["kind"], a["expected_cents"], a["actual_cents"])
        for a in alerts
    }
    assert observed == {
        ("ACC-MISSING", "missing_settlement", 700, 0),
        ("ACC-MISMATCH", "amount_mismatch", 1200, 1000),
        ("ACC-ORPHAN", "orphan_settlement", 0, 900),
        ("ACC-BALANCE", "balance_mismatch", 2000, 2500),
    }
    assert all(a["account_id"] != "ACC-HEALTHY" for a in alerts)

    persisted = _query(
        db,
        "SELECT account_id, kind, expected_cents, actual_cents "
        "FROM reconciliation_alerts ORDER BY account_id",
    )
    assert set(persisted) == observed
    assert len(persisted) == 4

    scoped = submission.recon_service.reconcile(account_id="ACC-MISMATCH")
    assert {(a["account_id"], a["kind"]) for a in scoped} == {
        ("ACC-MISMATCH", "amount_mismatch")
    }
    assert _scalar(
        db, "SELECT count(*) FROM reconciliation_alerts WHERE account_id = 'ACC-MISMATCH'"
    ) == 1
