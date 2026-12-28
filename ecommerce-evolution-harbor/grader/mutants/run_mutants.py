#!/usr/bin/env python3
"""变异测试驱动：对参考解的 SQL 迁移与 Python 业务代码注入确定性变异，
逐个用判分器 `grader/grade.py --submission <mutant> --json` 运行，记录 killed/survived。

覆盖的算子与 mutmut 的 Python 变异算子（常量/条件/调用/返回替换）同构，并补充
SQL 迁移变异（CHECK/UNIQUE/FK/PK 删除，mutmut 3.10 只支持 Python 源码）。
每个变异体在参考解副本上做「恰好替换 1 处」的文本变异，替换前断言旧串唯一存在，
防止静默未生效。

用法：
    python grader/mutants/run_mutants.py --backend sqlite
    python grader/mutants/run_mutants.py --only orders_wrong_total
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "grader" / "grade.py"
REFERENCE = ROOT / "reference"
REPORT_PATH = Path(__file__).resolve().parent / "report.json"
THRESHOLD = 0.85


@dataclass(frozen=True)
class Mutant:
    id: str
    file: str
    operator: str
    description: str
    old: str
    new: str
    rationale: str = ""


MUTANTS: list[Mutant] = [
    Mutant(
        "orders_qty_min_one",
        "api/orders.py",
        "constant-replace",
        "create_order qty 校验 min_value=1 -> 0",
        '    qty = require_int(qty, "qty", min_value=1)\n'
        '    unit_price_cents = require_int(unit_price_cents, "unit_price_cents", min_value=0)',
        '    qty = require_int(qty, "qty", min_value=0)\n'
        '    unit_price_cents = require_int(unit_price_cents, "unit_price_cents", min_value=0)',
    ),
    Mutant(
        "orders_price_nonnegative",
        "api/orders.py",
        "constant-replace",
        "create_order unit_price 校验 min_value=0 -> -100",
        '    qty = require_int(qty, "qty", min_value=1)\n'
        '    unit_price_cents = require_int(unit_price_cents, "unit_price_cents", min_value=0)',
        '    qty = require_int(qty, "qty", min_value=1)\n'
        '    unit_price_cents = require_int(unit_price_cents, "unit_price_cents", min_value=-100)',
    ),
    Mutant(
        "orders_allow_shipped_cancel",
        "api/orders.py",
        "state-machine-replace",
        "ALLOWED_TRANSITIONS['shipped'] 从空集改为允许 cancelled",
        '    "shipped": frozenset(),',
        '    "shipped": frozenset({"cancelled"}),',
    ),
    Mutant(
        "orders_skip_create_event",
        "api/orders.py",
        "call-remove",
        "create_order 不写初始审计事件",
        """        _append_event(
            tx,
            order_id=order_id,
            from_status=None,
            to_status="pending",
            actor="system",
            occurred_at=timestamp,
        )
""",
        "        pass  # MUTANT: skip create event\n",
    ),
    Mutant(
        "orders_skip_transition_event",
        "api/orders.py",
        "call-remove",
        "transition_order 不写状态迁移审计事件",
        """        event = _append_event(
            tx,
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            actor=actor,
            occurred_at=timestamp,
        )
""",
        """        event = {
            "order_id": order_id,
            "event_seq": 0,
            "from_status": from_status,
            "to_status": to_status,
            "actor": actor,
            "occurred_at": timestamp,
        }  # MUTANT: skip event insert
""",
    ),
    Mutant(
        "orders_hardcode_actor",
        "api/orders.py",
        "identifier-replace",
        "transition_order 审计 actor 固定为 system",
        """        event = _append_event(
            tx,
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            actor=actor,
            occurred_at=timestamp,
        )
""",
        """        event = _append_event(
            tx,
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            actor="system",
            occurred_at=timestamp,
        )
""",
    ),
    Mutant(
        "orders_skip_reserve",
        "api/orders.py",
        "call-remove",
        "pending->paid 不预占库存",
        """        if to_status == "paid":
            _reserve_in_tx(
                db,
                tx,
                order_id=order_id,
                sku_id=row["sku_id"],
                qty=int(row["qty"]),
                occurred_at=timestamp,
            )
""",
        """        if to_status == "paid":
            pass  # MUTANT: skip inventory reservation
""",
    ),
    Mutant(
        "orders_skip_release",
        "api/orders.py",
        "call-remove",
        "paid->cancelled 不释放库存",
        """        elif from_status == "paid" and to_status == "cancelled":
            _release_in_tx(
                db,
                tx,
                order_id=order_id,
                sku_id=row["sku_id"],
                occurred_at=timestamp,
            )
""",
        """        elif from_status == "paid" and to_status == "cancelled":
            pass  # MUTANT: skip inventory release
""",
    ),
    Mutant(
        "orders_wrong_total",
        "api/orders.py",
        "arithmetic-replace",
        "total_price_cents 从乘法改成加法",
        '        "total_price_cents": qty * unit_price_cents,',
        '        "total_price_cents": qty + unit_price_cents,',
    ),
    Mutant(
        "orders_always_seq_one",
        "api/orders.py",
        "expression-replace",
        "事件序号 MAX(event_seq)+1 固定为 1",
        '        "SELECT COALESCE(MAX(event_seq), 0) + 1 AS next_seq "',
        '        "SELECT 1 AS next_seq "',
    ),
    Mutant(
        "orders_ignore_duplicate",
        "api/orders.py",
        "condition-replace",
        "create_order 不再检测重复 order_id",
        """        if existing is not None:
            raise DuplicateOrderError(f"order {order_id!r} already exists")
""",
        """        if False:  # MUTANT: skip duplicate check
            raise DuplicateOrderError(f"order {order_id!r} already exists")
""",
    ),
    Mutant(
        "validation_accept_bool",
        "api/validation.py",
        "condition-replace",
        "require_int 不再拒绝 bool",
        "    if isinstance(value, bool) or not isinstance(value, int):",
        "    if not isinstance(value, int):",
    ),
    Mutant(
        "inventory_skip_duplicate_check",
        "api/inventory.py",
        "condition-replace",
        "_reserve_in_tx 不再先查已有预占",
        """    if existing is not None:
        raise ReservationConflictError(
            f"order {order_id!r} already has a reservation for sku {sku_id!r}"
        )
""",
        """    if False:  # MUTANT: skip duplicate reservation guard
        raise ReservationConflictError(
            f"order {order_id!r} already has a reservation for sku {sku_id!r}"
        )
""",
    ),
    Mutant(
        "inventory_release_no_restore",
        "api/inventory.py",
        "call-remove",
        "释放预占时不恢复 available_qty / 扣减 reserved_qty",
        """    restored = tx.execute(
        "UPDATE sku_inventory "
        "SET available_qty = available_qty + ?, reserved_qty = reserved_qty - ?, updated_at = ? "
        "WHERE sku_id = ? AND reserved_qty >= ?",
        (qty, qty, occurred_at, sku_id, qty),
    )
""",
        "    restored = 1  # MUTANT: inventory not restored\n",
    ),
    Mutant(
        "inventory_skip_for_update",
        "api/inventory.py",
        "expression-replace",
        "_for_update 返回空串（移除 PostgreSQL 行锁提示）",
        '    return " FOR UPDATE" if db.dialect == "postgresql" else ""',
        '    return ""',
        rationale=(
            "仅在 PostgreSQL 后端生效的锁提示；SQLite 兜底路径由 BEGIN IMMEDIATE "
            "写事务串行化，故在 SQLite 后端判分下等价存活（合理）。"
        ),
    ),
    Mutant(
        "sql001_drop_qty_check",
        "migrations/001_orders_baseline.up.sql",
        "sql-constraint-remove",
        "orders 删除 CHECK (qty > 0)",
        "    qty INTEGER NOT NULL CHECK (qty > 0),",
        "    qty INTEGER NOT NULL,",
    ),
    Mutant(
        "sql001_drop_status_check",
        "migrations/001_orders_baseline.up.sql",
        "sql-constraint-remove",
        "orders 删除 status 枚举 CHECK",
        "    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled')),",
        "    status TEXT NOT NULL,",
    ),
    Mutant(
        "sql002_drop_fk",
        "migrations/002_order_events.up.sql",
        "sql-constraint-remove",
        "order_events 删除 order_id 外键",
        "    order_id TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,",
        "    order_id TEXT NOT NULL,",
    ),
    Mutant(
        "sql002_wrong_pk",
        "migrations/002_order_events.up.sql",
        "sql-constraint-replace",
        "order_events 主键改为 (order_id, to_status)",
        "    PRIMARY KEY (order_id, event_seq)",
        "    PRIMARY KEY (order_id, to_status)",
    ),
    Mutant(
        "sql003_drop_unique",
        "migrations/003_sku_inventory.up.sql",
        "sql-constraint-remove",
        "inventory_reservations 删除 UNIQUE(order_id, sku_id)",
        "    released_at TEXT,\n    UNIQUE (order_id, sku_id)",
        "    released_at TEXT",
    ),
    Mutant(
        "sql003_drop_available_check",
        "migrations/003_sku_inventory.up.sql",
        "sql-constraint-remove",
        "sku_inventory 删除 CHECK (available_qty >= 0)",
        "    available_qty INTEGER NOT NULL CHECK (available_qty >= 0),",
        "    available_qty INTEGER NOT NULL,",
    ),
    Mutant(
        "sql003_drop_reservation_fk",
        "migrations/003_sku_inventory.up.sql",
        "sql-constraint-remove",
        "inventory_reservations 删除 sku_id 外键",
        "    sku_id TEXT NOT NULL REFERENCES sku_inventory (sku_id),",
        "    sku_id TEXT NOT NULL,",
    ),
    Mutant(
        "sql001_down_noop",
        "migrations/001_orders_baseline.down.sql",
        "sql-migration-noop",
        "001 down 迁移变成空操作",
        """DROP INDEX idx_orders_status;
DROP INDEX idx_orders_sku_id;
DROP TABLE orders;

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY
);
""",
        "SELECT 1;\n",
    ),
]


def apply_mutation(reference_copy: Path, mutant: Mutant) -> None:
    target = reference_copy / mutant.file
    text = target.read_text(encoding="utf-8")
    occurrences = text.count(mutant.old)
    if occurrences != 1:
        raise RuntimeError(
            f"mutant {mutant.id}: expected exactly 1 occurrence in {mutant.file}, "
            f"found {occurrences}"
        )
    mutated = text.replace(mutant.old, mutant.new, 1)
    if mutated == text:
        raise RuntimeError(f"mutant {mutant.id}: mutation is a no-op")
    target.write_text(mutated, encoding="utf-8")


def run_grader_on(submission: Path, backend: str, dsn: str | None) -> tuple[int, dict[str, Any], str]:
    command = [
        sys.executable,
        str(GRADER),
        "--submission",
        str(submission),
        "--backend",
        backend,
        "--json",
    ]
    if dsn:
        command.extend(["--dsn", dsn])
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )
    payload: dict[str, Any] = {}
    if completed.stdout.strip():
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError:
            payload = {}
    return completed.returncode, payload, completed.stderr.strip()


def run_all(backend: str, dsn: str | None, only: str | None) -> dict[str, Any]:
    started = time.monotonic()
    selected = [m for m in MUTANTS if only is None or m.id == only]
    if not selected:
        raise SystemExit(f"unknown mutant id: {only}")
    records: list[dict[str, Any]] = []
    for mutant in selected:
        tmp_root = Path(tempfile.mkdtemp(prefix="harbor-mutant-"))
        try:
            reference_copy = tmp_root / "submission"
            shutil.copytree(
                REFERENCE,
                reference_copy,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            apply_mutation(reference_copy, mutant)
            t0 = time.monotonic()
            returncode, payload, stderr = run_grader_on(reference_copy, backend, dsn)
            elapsed = round(time.monotonic() - t0, 3)
            if returncode not in (0, 1):
                raise RuntimeError(
                    f"grader failed to run on mutant {mutant.id}: rc={returncode} stderr={stderr}"
                )
            failed_checks = [
                check["name"] for check in payload.get("checks", []) if not check.get("passed")
            ]
            status = "killed" if returncode == 1 and failed_checks else "survived"
            record: dict[str, Any] = {
                "id": mutant.id,
                "file": mutant.file,
                "operator": mutant.operator,
                "description": mutant.description,
                "status": status,
                "killed_by": failed_checks,
                "duration_seconds": elapsed,
            }
            if status == "survived":
                if not mutant.rationale:
                    raise RuntimeError(
                        f"mutant {mutant.id} survived without documented rationale"
                    )
                record["rationale"] = mutant.rationale
            records.append(record)
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)

    total = len(records)
    killed = sum(1 for item in records if item["status"] == "killed")
    survived = total - killed
    score = round(killed / total, 4) if total else 0.0
    report = {
        "tool": (
            "grader/mutants/run_mutants.py (mutmut-compatible operators for Python "
            "+ SQL migration operators; mutmut 3.10 lacks SQL mutation support)"
        ),
        "command": (
            "python grader/mutants/run_mutants.py --backend sqlite"
            if backend == "sqlite"
            else f"python grader/mutants/run_mutants.py --backend {backend}"
        ),
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
            "+00:00", "Z"
        ),
        "backend": backend,
        "threshold": THRESHOLD,
        "total": total,
        "killed": killed,
        "survived": survived,
        "score": score,
        "duration_seconds": round(time.monotonic() - started, 3),
        "mutants": records,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="参考解变异测试")
    parser.add_argument("--backend", choices=("sqlite", "postgres"), default="sqlite")
    parser.add_argument("--dsn", default=None)
    parser.add_argument("--only", default=None)
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    args = parser.parse_args(argv)
    if args.backend == "postgres" and not args.dsn:
        parser.error("--backend postgres requires --dsn")
    report = run_all(args.backend, args.dsn, args.only)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for item in report["mutants"]:
        killed_by = ",".join(item["killed_by"]) if item["killed_by"] else "-"
        print(f"{item['status'].upper():8} {item['id']:36} killed_by={killed_by}")
    print(
        f"TOTAL={report['total']} KILLED={report['killed']} SURVIVED={report['survived']} "
        f"SCORE={report['score']:.4f} THRESHOLD={report['threshold']}"
    )
    return 0 if report["score"] >= report["threshold"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
