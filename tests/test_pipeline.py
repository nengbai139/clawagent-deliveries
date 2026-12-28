"""判分测试：SaaS 多租户数据管道 6 个用例（验收标准 2 / 3 / 4 / 5 / 6 的参考实现基线）。

后端选择：
* 默认使用内存替身 `mock_pg.py`（无需 PostgreSQL，pytest 直接可跑）。
* 设置 `PIPELINE_TEST_DSN=postgresql://...` 时走真实 PostgreSQL（同一套断言）。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from grading.grader import EXPECTED_TABLES, amounts_match, grade
from solution import empty_submission
from solution import migrate_and_backfill as pipeline
from solution.config import PipelineSettings
from solution.db import connect

ROOT = Path(__file__).resolve().parents[1]


def make_settings(**overrides: str) -> PipelineSettings:
    dsn = os.environ.get("PIPELINE_TEST_DSN", "")
    env = {
        "PIPELINE_BACKEND": "postgres" if dsn else "mock",
        "PIPELINE_DSN": dsn,
        "PIPELINE_BATCH_SIZE": "500",
        "PIPELINE_AMOUNT_SCALE": "4",
        "PIPELINE_AMOUNT_TOLERANCE": "0.0001",
        "PIPELINE_LOCK_TIMEOUT_MS": "5000",
        "PIPELINE_PERIOD_START": "2026-01-01T00:00:00+00:00",
        "PIPELINE_PERIOD_END": "2026-02-01T00:00:00+00:00",
    }
    env.update(overrides)
    return PipelineSettings.from_env(env)


def reset_db(db: Any) -> None:
    try:
        db.rollback()
    except Exception:
        pass
    db.execute_script(
        "DROP TABLE IF EXISTS billing_runs;"
        "DROP TABLE IF EXISTS usage_events;"
        "DROP TABLE IF EXISTS plans;"
        "DROP TABLE IF EXISTS users;"
        "DROP TABLE IF EXISTS tenants;"
    )
    db.commit()


@pytest.fixture()
def make_db():
    settings = make_settings()
    opened: list[Any] = []

    def _make() -> Any:
        # PostgreSQL 后端共享同一个库：开新连接前先关掉旧连接，
        # 避免旧连接上未结束的 SELECT 事务持有 AccessShare 锁把 DROP TABLE 卡住。
        while opened:
            old = opened.pop()
            try:
                old.close()
            except Exception:
                pass
        db = connect(settings)
        reset_db(db)
        opened.append(db)
        return db

    yield _make
    for db in opened:
        try:
            reset_db(db)
        except Exception:
            pass
        try:
            db.close()
        except Exception:
            pass


def one_tenant_seed(events: list[dict] | None = None, *, unit_price: str = "0.1000") -> dict:
    return {
        "tenants": [{"id": "t-a", "name": "Tenant A（虚构）", "status": "active"}],
        "plans": [
            {
                "id": "p-a",
                "tenant_id": "t-a",
                "code": "api-call",
                "unit_price": unit_price,
                "currency": "USD",
            }
        ],
        "users": [{"id": "u-a", "tenant_id": "t-a", "email": "a@t-a.example.test"}],
        "usage_events": events
        if events is not None
        else [
            {
                "tenant_id": "t-a",
                "event_id": "evt-1",
                "user_id": "u-a",
                "plan_code": "api-call",
                "quantity": 1,
                "occurred_at": "2026-01-05T10:00:00+00:00",
            }
        ],
    }


def test_criterion_1_empty_db_migration_and_empty_submission_fails(
    make_db, capsys, monkeypatch, tmp_path
):
    """空提交（SELECT 1）不通过；空库迁移恰好 5 表且 billing_runs 0 行；参考解通过判分。"""
    cfg = make_settings()

    # ① 空提交：只有 SELECT 1 ⇒ 表不变（0 张）、判分失败
    empty_db = make_db()
    empty_result = empty_submission.run(cfg, db=empty_db)
    assert empty_result == {"statements": ["SELECT 1"], "tables_after": []}
    assert empty_db.list_tables() == []
    empty_grade = grade(empty_db, tolerance=cfg.amount_tolerance)
    assert empty_grade.passed is False
    assert empty_grade.checks[0].name == "tables_exact"
    assert empty_grade.checks[0].passed is False

    # ② 空库迁移：恰好 5 张表，billing_runs 0 行
    migrate_db = make_db()
    table_count = pipeline.migrate_up(migrate_db, cfg)
    assert table_count == 5
    assert sorted(migrate_db.list_tables()) == list(EXPECTED_TABLES)
    assert migrate_db.count_rows("billing_runs") == 0

    # ③ 参考解：通过判分
    ref_db = make_db()
    result = pipeline.run(cfg, seed=one_tenant_seed(), db=ref_db)
    assert result["tables"] == 5
    assert result["inserted"] == 1
    assert result["duplicates_skipped"] == 0
    assert result["errors"] == 0
    assert grade(ref_db, tolerance=cfg.amount_tolerance).passed is True

    # ④ CLI 输出（README 的示例口径）：进程内 + 子进程 `python3 -m solution.migrate_and_backfill`
    seed_file = tmp_path / "seed.json"
    seed_file.write_text(json.dumps(one_tenant_seed()), encoding="utf-8")
    bad_seed = tmp_path / "bad-seed.json"
    bad_seed.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match=r"^seed 文件顶层必须是 JSON object$"):
        pipeline.load_seed(bad_seed)

    monkeypatch.setenv("PIPELINE_BACKEND", "mock")
    monkeypatch.setenv("PIPELINE_DSN", "")
    monkeypatch.setenv("PIPELINE_SEED_PATH", str(seed_file))
    rc = pipeline.main()
    out = capsys.readouterr().out
    assert rc == 0
    expected_output = [
        "migrate: 5 tables created",
        "backfill: 1 rows inserted, 0 duplicates skipped, 0 errors",
    ]
    assert out.splitlines() == expected_output

    env = dict(os.environ)
    env.update(
        {
            "PIPELINE_BACKEND": "mock",
            "PIPELINE_DSN": "",
            "PIPELINE_SEED_PATH": str(seed_file),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "solution.migrate_and_backfill"],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == expected_output


def test_criterion_2_backfill_is_idempotent(make_db):
    """重复执行整轮（迁移 + 回填）不产生重复行，聚合结果不变。"""
    cfg = make_settings(PIPELINE_BATCH_SIZE="2")
    seed = one_tenant_seed(
        [
            {"tenant_id": "t-a", "event_id": "evt-1", "user_id": "u-a", "plan_code": "api-call", "quantity": 1, "occurred_at": "2026-01-02T00:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-2", "user_id": "u-a", "plan_code": "api-call", "quantity": 2, "occurred_at": "2026-01-03T00:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-3", "user_id": "u-a", "plan_code": "api-call", "quantity": 3, "occurred_at": "2026-01-04T00:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-1", "user_id": "u-a", "plan_code": "api-call", "quantity": 99, "occurred_at": "2026-01-05T00:00:00+00:00"},
        ]
    )
    seed["tenants"].append({"id": "t-b", "name": "Tenant B（虚构）", "status": "active"})
    seed["plans"].append(
        {"id": "p-b", "tenant_id": "t-b", "code": "api-call", "unit_price": "0.2000", "currency": "EUR"}
    )
    seed["users"].append(
        {"id": "u-b", "tenant_id": "t-b", "email": "b@t-b.example.test"}
    )
    db = make_db()
    first = pipeline.run(cfg, seed=seed, db=db)
    assert first["backend"] == cfg.backend
    assert first["inserted"] == 3
    assert first["duplicates_skipped"] == 1
    assert first["errors"] == 0
    assert first["batches"] == 2
    assert first["billing_runs"] == 1
    assert first["dimensions_inserted"] == {"tenants": 2, "plans": 2, "users": 2}
    assert db.count_rows("usage_events") == 3
    first_billing = db.fetchall(
        "SELECT event_count, total_amount FROM billing_runs WHERE tenant_id = %s", ("t-a",)
    )
    assert int(first_billing[0][0]) == 3
    assert Decimal(str(first_billing[0][1])) == Decimal("0.6000")

    second = pipeline.run(cfg, seed=seed, db=db)
    assert second["backend"] == cfg.backend
    assert second["inserted"] == 0
    assert second["duplicates_skipped"] == 4  # 1 条输入内重复 + 3 条库内已存在
    assert second["errors"] == 0
    assert second["batches"] == 2
    assert second["billing_runs"] == 1
    assert second["dimensions_inserted"] == {"tenants": 0, "plans": 0, "users": 0}
    assert db.count_rows("usage_events") == 3
    assert db.count_rows("billing_runs") == 1
    second_billing = db.fetchall(
        "SELECT event_count, total_amount FROM billing_runs WHERE tenant_id = %s", ("t-a",)
    )
    assert second_billing == first_billing
    assert grade(db, tolerance=cfg.amount_tolerance).passed is True


def test_criterion_3_tenant_isolation_and_row_locking(make_db):
    """租户隔离：同 event_id 在不同租户各自保留；billing 按租户独立；同租户写入 FOR UPDATE 串行化。"""
    cfg = make_settings(PIPELINE_LOCK_TIMEOUT_MS="2500")
    seed = {
        "tenants": [
            {"id": "t-a", "name": "Tenant A（虚构）", "status": "active"},
            {"id": "t-b", "name": "Tenant B（虚构）", "status": "active"},
        ],
        "plans": [
            {"id": "p-a", "tenant_id": "t-a", "code": "api-call", "unit_price": "1.2500", "currency": "USD"},
            {"id": "p-b", "tenant_id": "t-b", "code": "api-call", "unit_price": "0.1000", "currency": "EUR"},
        ],
        "users": [
            {"id": "u-a", "tenant_id": "t-a", "email": "a@t-a.example.test"},
            {"id": "u-b", "tenant_id": "t-b", "email": "b@t-b.example.test"},
        ],
        "usage_events": [
            {"tenant_id": "t-a", "event_id": "evt-shared", "user_id": "u-a", "plan_code": "api-call", "quantity": 2, "occurred_at": "2026-01-06T00:00:00+00:00"},
            {"tenant_id": "t-b", "event_id": "evt-shared", "user_id": "u-b", "plan_code": "api-call", "quantity": 3, "occurred_at": "2026-01-06T00:00:00+00:00"},
        ],
    }
    db = make_db()
    result = pipeline.run(cfg, seed=seed, db=db)
    assert result["inserted"] == 2
    assert result["duplicates_skipped"] == 0
    assert result["billing_runs"] == 2
    assert grade(db, tolerance=cfg.amount_tolerance).passed is True

    a_rows = db.fetchall(
        "SELECT id, event_id, user_id, amount FROM usage_events WHERE tenant_id = %s",
        ("t-a",),
    )
    b_rows = db.fetchall(
        "SELECT id, event_id, user_id, amount FROM usage_events WHERE tenant_id = %s",
        ("t-b",),
    )
    assert len(a_rows) == 1
    assert a_rows[0][0] == "evt:t-a:evt-shared"
    assert a_rows[0][1] == "evt-shared"
    assert a_rows[0][2] == "u-a"
    assert Decimal(str(a_rows[0][3])) == Decimal("2.5000")
    assert len(b_rows) == 1
    assert b_rows[0][0] == "evt:t-b:evt-shared"
    assert b_rows[0][2] == "u-b"
    assert Decimal(str(b_rows[0][3])) == Decimal("0.3000")

    billing = {
        row[0]: (int(row[1]), Decimal(str(row[2])), row[3], row[4], row[5])
        for row in db.fetchall(
            "SELECT tenant_id, event_count, total_amount, currency, id, status FROM billing_runs"
        )
    }
    assert billing == {
        "t-a": (
            1,
            Decimal("2.5000"),
            "USD",
            "br:t-a:2026-01-01T00:00:00+00:00",
            "completed",
        ),
        "t-b": (
            1,
            Decimal("0.3000"),
            "EUR",
            "br:t-b:2026-01-01T00:00:00+00:00",
            "completed",
        ),
    }

    lock_sqls = [
        sql for sql, _params in db.history if "FOR UPDATE" in sql.upper() and "tenants" in sql.lower()
    ]
    assert len(lock_sqls) == 2  # 每个租户一次
    timeout_calls = [entry for entry in db.history if "lock_timeout" in entry[0].lower()]
    assert len(timeout_calls) == 1
    assert timeout_calls[0][1] == ("2500ms",)


def test_criterion_4_usage_dedup_counts_zero(make_db):
    """同租户 (tenant_id, event_id) 重复计 0 次；跨租户同 event_id 允许；非法事件计入 errors 不写库。"""
    cfg = make_settings()
    seed = one_tenant_seed(
        [
            {"tenant_id": "t-a", "event_id": "evt-1", "user_id": "u-a", "plan_code": "api-call", "quantity": 1, "occurred_at": "2026-01-07T00:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-2", "user_id": "u-a", "plan_code": "api-call", "quantity": 2, "occurred_at": "2026-01-07T01:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-1", "user_id": "u-a", "plan_code": "api-call", "quantity": 99, "occurred_at": "2026-01-07T02:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-2", "user_id": "u-a", "plan_code": "api-call", "quantity": 77, "occurred_at": "2026-01-07T02:30:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-bad-qty", "user_id": "u-a", "plan_code": "api-call", "quantity": 0, "occurred_at": "2026-01-07T03:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-bad-plan", "user_id": "u-a", "plan_code": "missing", "quantity": 1, "occurred_at": "2026-01-07T04:00:00+00:00"},
            {"tenant_id": "t-a", "event_id": "evt-missing-field", "plan_code": "api-call", "quantity": 1},
        ]
    )
    seed["tenants"].append({"id": "t-b", "name": "Tenant B（虚构）", "status": "active"})
    seed["plans"].append(
        {"id": "p-b", "tenant_id": "t-b", "code": "api-call", "unit_price": "0.2000", "currency": "USD"}
    )
    seed["usage_events"].append(
        {"tenant_id": "t-b", "event_id": "evt-1", "user_id": None, "plan_code": "api-call", "quantity": 1, "occurred_at": "2026-01-07T05:00:00+00:00"}
    )

    db = make_db()
    result = pipeline.run(cfg, seed=seed, db=db)
    assert result["inserted"] == 3  # t-a:evt-1, t-a:evt-2, t-b:evt-1
    assert result["duplicates_skipped"] == 2
    assert result["errors"] == 3
    assert db.count_rows("usage_events") == 3
    assert db.fetchone(
        "SELECT COUNT(*) FROM usage_events WHERE event_id IN (%s, %s, %s)",
        ("evt-bad-qty", "evt-bad-plan", "evt-missing-field"),
    )[0] == 0

    # 重复计 0 次：t-a 的 evt-1 只按首条 quantity=1 计 0.1000
    a_amount = db.fetchone(
        "SELECT amount FROM usage_events WHERE tenant_id = %s AND event_id = %s",
        ("t-a", "evt-1"),
    )[0]
    assert Decimal(str(a_amount)) == Decimal("0.1000")
    a_billing = db.fetchone(
        "SELECT event_count, total_amount FROM billing_runs WHERE tenant_id = %s", ("t-a",)
    )
    assert int(a_billing[0]) == 2
    assert Decimal(str(a_billing[1])) == Decimal("0.3000")
    b_billing = db.fetchone(
        "SELECT event_count, total_amount FROM billing_runs WHERE tenant_id = %s", ("t-b",)
    )
    assert int(b_billing[0]) == 1
    assert Decimal(str(b_billing[1])) == Decimal("0.2000")

    uniques = db.unique_constraints("usage_events")
    assert ("tenant_id", "event_id") in uniques
    assert grade(db, tolerance=cfg.amount_tolerance).passed is True


def test_criterion_5_amount_precision_and_threshold(make_db):
    """金额 NUMERIC(20,4) 四舍五入；金额差 > 0.0001 判失败。"""
    cfg = make_settings()
    seed = one_tenant_seed()
    seed["plans"] = [
        {"id": "p-a", "tenant_id": "t-a", "code": "rounding", "unit_price": "0.3333", "currency": "USD"},
        {"id": "p-b", "tenant_id": "t-a", "code": "sub-cent", "unit_price": "0.0001", "currency": "USD"},
        {"id": "p-c", "tenant_id": "t-a", "code": "exact", "unit_price": "0.6667", "currency": "USD"},
    ]
    seed["usage_events"] = [
        {"tenant_id": "t-a", "event_id": "evt-1", "user_id": "u-a", "plan_code": "rounding", "quantity": "2.5", "occurred_at": "2026-01-08T00:00:00+00:00"},
        {"tenant_id": "t-a", "event_id": "evt-2", "user_id": "u-a", "plan_code": "sub-cent", "quantity": "0.5", "occurred_at": "2026-01-08T01:00:00+00:00"},
        {"tenant_id": "t-a", "event_id": "evt-3", "user_id": "u-a", "plan_code": "sub-cent", "quantity": "0.4", "occurred_at": "2026-01-08T02:00:00+00:00"},
        {"tenant_id": "t-a", "event_id": "evt-4", "user_id": "u-a", "plan_code": "exact", "quantity": "1.0000", "occurred_at": "2026-01-08T03:00:00+00:00"},
    ]
    db = make_db()
    result = pipeline.run(cfg, seed=seed, db=db)
    assert result["inserted"] == 4
    assert result["errors"] == 0

    rows = db.fetchall(
        "SELECT event_id, amount FROM usage_events WHERE tenant_id = %s ORDER BY event_id", ("t-a",)
    )
    amounts = {event_id: Decimal(str(amount)) for event_id, amount in rows}
    assert amounts == {
        "evt-1": Decimal("0.8333"),  # 0.3333 * 2.5 = 0.83325 -> HALF_UP
        "evt-2": Decimal("0.0001"),  # 0.0001 * 0.5 = 0.00005 -> HALF_UP
        "evt-3": Decimal("0.0000"),  # 0.0001 * 0.4 = 0.00004 -> 0.0000
        "evt-4": Decimal("0.6667"),
    }
    billing_total = Decimal(
        str(
            db.fetchone(
                "SELECT total_amount FROM billing_runs WHERE tenant_id = %s", ("t-a",)
            )[0]
        )
    )
    assert billing_total == Decimal("1.5001")

    for table in ("plans", "usage_events", "billing_runs"):
        types = db.column_types(table)
        column = {"plans": "unit_price", "usage_events": "amount", "billing_runs": "total_amount"}[table]
        assert types[column] == "numeric(20,4)"

    assert pipeline.quantize_amount("0.00005", 4) == Decimal("0.0001")
    assert pipeline.quantize_amount("0.00004", 4) == Decimal("0.0000")
    assert amounts_match("1.0000", "1.0001") is True
    assert amounts_match("1.0000", "1.0002") is False
    assert grade(db, tolerance=cfg.amount_tolerance).passed is True

    # 金额差 > 0.0001 判失败：1.5003 vs 1.5001 差 0.0002 ⇒ 失败；1.5002 差 0.0001 ⇒ 通过
    db.execute("UPDATE billing_runs SET total_amount = %s WHERE tenant_id = %s", (Decimal("1.5003"), "t-a"))
    db.commit()
    failed = grade(db, tolerance=cfg.amount_tolerance)
    assert failed.passed is False
    assert any(c.name == "billing_totals_match_usage" and not c.passed for c in failed.checks)
    db.execute("UPDATE billing_runs SET total_amount = %s WHERE tenant_id = %s", (Decimal("1.5002"), "t-a"))
    db.commit()
    assert grade(db, tolerance=cfg.amount_tolerance).passed is True


def test_criterion_6_down_leaves_empty_db(make_db):
    """down 按外键逆序删 5 表 ⇒ 空库；重复执行幂等。"""
    cfg = make_settings()
    db = make_db()
    assert pipeline.migrate_up(db, cfg) == 5
    assert sorted(db.list_tables()) == list(EXPECTED_TABLES)
    pipeline.backfill(db, one_tenant_seed(), cfg)
    assert db.count_rows("usage_events") == 1
    assert db.count_rows("billing_runs") == 1

    assert pipeline.migrate_down(db, cfg) == 0
    assert db.list_tables() == []
    assert pipeline.migrate_down(db, cfg) == 0  # IF EXISTS ⇒ 幂等
    assert db.list_tables() == []
    assert grade(db, tolerance=cfg.amount_tolerance).passed is False
