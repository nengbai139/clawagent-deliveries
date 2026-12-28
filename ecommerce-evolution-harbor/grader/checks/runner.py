"""判例实现：只校验迁移后的 schema 与公开接口行为，不比对文件哈希或实现写法。

每个判例在全新数据库（先执行 env/init.sql，再按序执行提交的 *.up.sql）上独立运行，
互不污染，保证空提交必然失败、参考解全部通过。
"""

from __future__ import annotations

import importlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Barrier
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
INIT_SQL = ROOT / "env" / "init.sql"

MIGRATION_RE = re.compile(r"^(\d+)_[a-z0-9_]+\.up\.sql$")


@dataclass
class CheckResult:
    name: str
    round: int
    passed: bool
    detail: str


class SubmissionError(AssertionError):
    """提交内容不满足判例（与判官自身异常区分）。"""


def _fail(message: str) -> None:
    raise SubmissionError(message)


# ---------------------------------------------------------------------------
# schema introspection helpers（SQLite / PostgreSQL）
# ---------------------------------------------------------------------------
def _table_names(backend: Any) -> set[str]:
    if backend.kind == "sqlite":
        rows = backend.query("SELECT name FROM sqlite_master WHERE type = 'table'")
    else:
        rows = backend.query(
            "SELECT table_name AS name FROM information_schema.tables "
            "WHERE table_schema = current_schema()"
        )
    return {str(row["name"]) for row in rows}


def _table_columns(backend: Any, table: str) -> dict[str, dict[str, Any]]:
    if backend.kind == "sqlite":
        rows = backend.query(f'PRAGMA table_info("{table}")')
        return {
            str(row["name"]): {
                "notnull": bool(row["notnull"]) or int(row["pk"]) > 0,
                "pk": int(row["pk"]),
                "type": str(row["type"]),
            }
            for row in rows
        }
    rows = backend.query(
        "SELECT column_name, is_nullable FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = ? ORDER BY ordinal_position",
        (table,),
    )
    return {
        str(row["column_name"]): {
            "notnull": row["is_nullable"] == "NO",
            "pk": 0,
            "type": "",
        }
        for row in rows
    }


def _primary_key_columns(backend: Any, table: str) -> list[str]:
    if backend.kind == "sqlite":
        cols = _table_columns(backend, table)
        return [name for name, info in sorted(cols.items(), key=lambda kv: kv[1]["pk"]) if info["pk"]]
    rows = backend.query(
        "SELECT kcu.column_name AS col FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
        "WHERE tc.table_schema = current_schema() AND tc.table_name = ? "
        "  AND tc.constraint_type = 'PRIMARY KEY' ORDER BY kcu.ordinal_position",
        (table,),
    )
    return [str(row["col"]) for row in rows]


def _unique_column_sets(backend: Any, table: str) -> list[list[str]]:
    if backend.kind == "sqlite":
        sets: list[list[str]] = []
        for index in backend.query(f'PRAGMA index_list("{table}")'):
            if not int(index["unique"]):
                continue
            cols = [
                str(info["name"])
                for info in sorted(
                    backend.query(f'PRAGMA index_info("{index["name"]}")'),
                    key=lambda r: int(r["seqno"]),
                )
                if info["name"] is not None
            ]
            sets.append(cols)
        return sets
    rows = backend.query(
        "SELECT tc.constraint_name AS name, kcu.column_name AS col, kcu.ordinal_position AS pos "
        "FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
        "WHERE tc.table_schema = current_schema() AND tc.table_name = ? "
        "  AND tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE') "
        "ORDER BY tc.constraint_name, kcu.ordinal_position",
        (table,),
    )
    grouped: dict[str, list[tuple[int, str]]] = {}
    for row in rows:
        grouped.setdefault(str(row["name"]), []).append((int(row["pos"]), str(row["col"])))
    return [[col for _, col in sorted(items)] for items in grouped.values()]


def _foreign_keys(backend: Any, table: str) -> list[dict[str, str]]:
    if backend.kind == "sqlite":
        rows = backend.query(f'PRAGMA foreign_key_list("{table}")')
        return [
            {"from": str(row["from"]), "table": str(row["table"]), "to": str(row["to"])}
            for row in rows
        ]
    rows = backend.query(
        "SELECT kcu.column_name AS from_col, ccu.table_name AS target_table, "
        "       ccu.column_name AS to_col "
        "FROM information_schema.referential_constraints rc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON rc.constraint_name = kcu.constraint_name "
        " AND rc.constraint_schema = kcu.constraint_schema "
        "JOIN information_schema.constraint_column_usage ccu "
        "  ON rc.unique_constraint_name = ccu.constraint_name "
        " AND rc.unique_constraint_schema = ccu.constraint_schema "
        "WHERE rc.constraint_schema = current_schema() AND kcu.table_name = ?",
        (table,),
    )
    return [
        {
            "from": str(row["from_col"]),
            "table": str(row["target_table"]),
            "to": str(row["to_col"]),
        }
        for row in rows
    ]


def _index_column_sets(backend: Any, table: str) -> list[list[str]]:
    if backend.kind == "sqlite":
        result: list[list[str]] = []
        for index in backend.query(f'PRAGMA index_list("{table}")'):
            cols = [
                str(info["name"])
                for info in sorted(
                    backend.query(f'PRAGMA index_info("{index["name"]}")'),
                    key=lambda r: int(r["seqno"]),
                )
                if info["name"] is not None
            ]
            result.append(cols)
        return result
    rows = backend.query(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = current_schema() AND tablename = ?",
        (table,),
    )
    result = []
    for row in rows:
        definition = str(row["indexdef"])
        match = re.search(r"\(([^()]*)\)\s*$", definition)
        if match:
            cols = [part.strip().strip('"') for part in match.group(1).split(",")]
            result.append(cols)
    return result


# ---------------------------------------------------------------------------
# assertion helpers
# ---------------------------------------------------------------------------
def _api_error_class(api: Any, name: str) -> type[BaseException]:
    cls = getattr(api, name, None)
    if cls is None:
        errors_mod = getattr(api, "errors", None)
        cls = getattr(errors_mod, name, None) if errors_mod is not None else None
    if cls is None:
        _fail(f"api is missing error class {name}")
    return cls


def _expect_api_error(api: Any, name: str, fn: Callable[[], Any], label: str) -> BaseException:
    cls = _api_error_class(api, name)
    try:
        fn()
    except cls as exc:
        return exc
    except Exception as exc:  # 类型不符：明确报出实际类型
        _fail(f"{label}: expected {name}, got {type(exc).__name__}: {exc}")
    _fail(f"{label}: expected {name}, but call succeeded")


def _expect_db_error(backend: Any, sql: str, params: tuple[Any, ...], label: str) -> None:
    try:
        backend.execute(sql, params)
    except Exception:
        return
    _fail(f"{label}: expected database constraint error, but statement succeeded")


def _expect_equal(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        _fail(f"{label}: expected {expected!r}, got {actual!r}")


def _expect_true(condition: bool, label: str) -> None:
    if not condition:
        _fail(label)


# ---------------------------------------------------------------------------
# submission loading
# ---------------------------------------------------------------------------
def discover_migrations(submission_dir: Path) -> list[dict[str, Any]]:
    migration_dir = submission_dir / "migrations"
    if not migration_dir.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for up_path in sorted(migration_dir.glob("*.up.sql")):
        match = MIGRATION_RE.match(up_path.name)
        if not match:
            continue
        down_path = up_path.with_name(up_path.name[: -len(".up.sql")] + ".down.sql")
        entries.append(
            {
                "round": int(match.group(1)),
                "up": up_path,
                "down": down_path,
                "down_exists": down_path.is_file(),
            }
        )
    entries.sort(key=lambda item: item["up"].name)
    return entries


class CheckContext:
    def __init__(
        self,
        submission_dir: Path,
        backend: Any,
        migrations: list[dict[str, Any]],
    ) -> None:
        self.submission_dir = submission_dir
        self.backend = backend
        self.migrations = migrations
        self._api: Any = None

    @property
    def api_dsn(self) -> str:
        return self.backend.api_dsn

    def api(self) -> Any:
        if self._api is not None:
            return self._api
        submission_str = str(self.submission_dir.resolve())
        if submission_str not in sys.path:
            sys.path.insert(0, submission_str)
        for module_name in list(sys.modules):
            if module_name == "api" or module_name.startswith("api."):
                del sys.modules[module_name]
        importlib.invalidate_caches()
        try:
            self._api = importlib.import_module("api")
        except Exception as exc:
            _fail(f"cannot import api package from submission: {type(exc).__name__}: {exc}")
        return self._api

    def connect(self) -> Any:
        api = self.api()
        db_mod = getattr(api, "db", None)
        connector = getattr(db_mod, "connect", None) if db_mod is not None else None
        if connector is None:
            connector = getattr(api, "connect", None)
        if connector is None:
            _fail("api does not expose db.connect(dsn)")
        return connector(self.api_dsn)


# ---------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------
def check_r1_migrations_present(ctx: CheckContext) -> str:
    migrations = ctx.migrations
    if not migrations:
        _fail("no migrations/*.up.sql found")
    rounds_present = {item["round"] for item in migrations}
    for required_round in (1, 2, 3):
        _expect_true(required_round in rounds_present, f"missing migration for round {required_round}")
    missing_down = [item["up"].name for item in migrations if not item["down_exists"]]
    if missing_down:
        _fail(f"migration missing matching down file: {missing_down}")
    return f"{len(migrations)} migration pairs present (rounds {sorted(rounds_present)})"


def check_r1_schema_orders(ctx: CheckContext) -> str:
    backend = ctx.backend
    _expect_true("orders" in _table_names(backend), "table orders missing")
    columns = _table_columns(backend, "orders")
    required = {
        "order_id",
        "sku_id",
        "qty",
        "unit_price_cents",
        "status",
        "created_at",
    }
    missing = required - set(columns)
    if missing:
        _fail(f"orders missing columns: {sorted(missing)}")
    for name in required:
        _expect_true(columns[name]["notnull"], f"orders.{name} must be NOT NULL")
    _expect_equal(_primary_key_columns(backend, "orders"), ["order_id"], "orders primary key")
    insert_sql = (
        "INSERT INTO orders (order_id, sku_id, qty, unit_price_cents, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    _expect_db_error(
        backend, insert_sql, ("SQL-BAD-QTY", "SKU-X", 0, 100, "pending", "2026-01-01T00:00:00Z"),
        "orders CHECK qty > 0",
    )
    _expect_db_error(
        backend, insert_sql, ("SQL-BAD-PRICE", "SKU-X", 1, -1, "pending", "2026-01-01T00:00:00Z"),
        "orders CHECK unit_price_cents >= 0",
    )
    _expect_db_error(
        backend, insert_sql, ("SQL-BAD-STATUS", "SKU-X", 1, 100, "bogus", "2026-01-01T00:00:00Z"),
        "orders CHECK status enum",
    )
    backend.execute(
        insert_sql, ("SQL-OK-1", "SKU-X", 2, 150, "pending", "2026-01-01T00:00:00Z")
    )
    return "orders schema + CHECK constraints verified"


def check_r1_order_lifecycle(ctx: CheckContext) -> str:
    api = ctx.api()
    db = ctx.connect()
    try:
        api.seed_inventory(db, "SKU-R1", 100, updated_at="2026-01-01T00:00:00Z")
        _expect_api_error(
            api, "ValidationError",
            lambda: api.create_order(db, "", "SKU-R1", 1, 100),
            "empty order_id",
        )
        _expect_api_error(
            api, "ValidationError",
            lambda: api.create_order(db, "O-BAD1", "SKU-R1", 0, 100),
            "qty 0",
        )
        _expect_api_error(
            api, "ValidationError",
            lambda: api.create_order(db, "O-BAD2", "SKU-R1", True, 100),
            "bool qty",
        )
        _expect_api_error(
            api, "ValidationError",
            lambda: api.create_order(db, "O-BAD3", "SKU-R1", 1, -5),
            "negative price",
        )
        order = api.create_order(
            db, "O-R1-1", "SKU-R1", 3, 1999, created_at="2026-01-02T03:04:05Z"
        )
        _expect_equal(order["status"], "pending", "new order status")
        _expect_equal(order["total_price_cents"], 5997, "total_price_cents")
        _expect_api_error(
            api, "DuplicateOrderError",
            lambda: api.create_order(db, "O-R1-1", "SKU-R1", 1, 100),
            "duplicate order_id",
        )
        _expect_api_error(
            api, "InvalidTransitionError",
            lambda: api.transition_order(db, "O-R1-1", "shipped"),
            "pending -> shipped",
        )
        _expect_equal(api.get_order(db, "O-R1-1")["status"], "pending", "status after rejected move")
        paid = api.transition_order(db, "O-R1-1", "paid", actor="alice")
        _expect_equal(paid["status"], "paid", "pending -> paid")
        shipped = api.transition_order(db, "O-R1-1", "shipped", actor="alice")
        _expect_equal(shipped["status"], "shipped", "paid -> shipped")
        _expect_api_error(
            api, "InvalidTransitionError",
            lambda: api.transition_order(db, "O-R1-1", "cancelled"),
            "shipped -> cancelled",
        )
        api.create_order(db, "O-R1-2", "SKU-R1", 1, 500)
        cancelled = api.transition_order(db, "O-R1-2", "cancelled")
        _expect_equal(cancelled["status"], "cancelled", "pending -> cancelled")
        _expect_api_error(
            api, "InvalidTransitionError",
            lambda: api.transition_order(db, "O-R1-2", "paid"),
            "cancelled -> paid",
        )
        _expect_api_error(
            api, "OrderNotFoundError",
            lambda: api.transition_order(db, "O-UNKNOWN", "paid"),
            "unknown order",
        )
        _expect_true(api.get_order(db, "O-UNKNOWN") is None, "get_order unknown returns None")
    finally:
        db.close()
    return "order creation/validation/state machine verified"


def check_r2_schema_order_events(ctx: CheckContext) -> str:
    backend = ctx.backend
    _expect_true("order_events" in _table_names(backend), "table order_events missing")
    columns = _table_columns(backend, "order_events")
    required = {"order_id", "event_seq", "from_status", "to_status", "actor", "occurred_at"}
    missing = required - set(columns)
    if missing:
        _fail(f"order_events missing columns: {sorted(missing)}")
    for name in ("order_id", "event_seq", "to_status", "actor", "occurred_at"):
        _expect_true(columns[name]["notnull"], f"order_events.{name} must be NOT NULL")
    _expect_equal(
        _primary_key_columns(backend, "order_events"),
        ["order_id", "event_seq"],
        "order_events primary key",
    )
    fks = _foreign_keys(backend, "order_events")
    _expect_true(
        any(fk["from"] == "order_id" and fk["table"] == "orders" and fk["to"] == "order_id" for fk in fks),
        f"order_events.order_id must point to orders(order_id); got {fks}",
    )
    insert_order = (
        "INSERT INTO orders (order_id, sku_id, qty, unit_price_cents, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    backend.execute(insert_order, ("E-1", "SKU-E", 1, 100, "pending", "2026-01-01T00:00:00Z"))
    insert_event = (
        "INSERT INTO order_events (order_id, event_seq, from_status, to_status, actor, occurred_at) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    _expect_db_error(
        backend, insert_event, ("E-1", 0, None, "pending", "system", "2026-01-01T00:00:00Z"),
        "order_events CHECK event_seq >= 1",
    )
    _expect_db_error(
        backend, insert_event, ("E-1", 1, None, "bogus", "system", "2026-01-01T00:00:00Z"),
        "order_events CHECK to_status enum",
    )
    _expect_db_error(
        backend, insert_event, ("E-MISSING", 1, None, "pending", "system", "2026-01-01T00:00:00Z"),
        "order_events FK order_id",
    )
    backend.execute(
        insert_event, ("E-1", 1, None, "pending", "system", "2026-01-01T00:00:00Z")
    )
    _expect_db_error(
        backend, insert_event, ("E-1", 1, None, "pending", "system", "2026-01-01T00:00:00Z"),
        "order_events PK (order_id, event_seq)",
    )
    return "order_events schema + PK/FK/CHECK constraints verified"


def check_r2_audit_events(ctx: CheckContext) -> str:
    api = ctx.api()
    db = ctx.connect()
    try:
        api.seed_inventory(db, "SKU-E", 50, updated_at="2026-01-01T00:00:00Z")
        api.create_order(
            db, "E-ORDER-1", "SKU-E", 2, 300, created_at="2026-01-02T00:00:00Z"
        )
        events = api.list_order_events(db, "E-ORDER-1")
        _expect_equal(len(events), 1, "event count after create")
        _expect_equal(events[0]["event_seq"], 1, "first event_seq")
        _expect_true(events[0]["from_status"] is None, "first event from_status must be None")
        _expect_equal(events[0]["to_status"], "pending", "first event to_status")
        _expect_equal(events[0]["actor"], "system", "first event actor")
        _expect_equal(events[0]["occurred_at"], "2026-01-02T00:00:00Z", "first event occurred_at")

        api.transition_order(
            db, "E-ORDER-1", "paid", actor="alice", occurred_at="2026-01-02T01:00:00Z"
        )
        _expect_api_error(
            api, "InvalidTransitionError",
            lambda: api.transition_order(db, "E-ORDER-1", "paid", actor="mallory"),
            "paid -> paid",
        )
        events = api.list_order_events(db, "E-ORDER-1")
        _expect_equal([event["event_seq"] for event in events], [1, 2], "ordered event_seq")
        _expect_equal(events[1]["from_status"], "pending", "second event from_status")
        _expect_equal(events[1]["to_status"], "paid", "second event to_status")
        _expect_equal(events[1]["actor"], "alice", "second event actor")
        _expect_equal(events[1]["occurred_at"], "2026-01-02T01:00:00Z", "second event occurred_at")
        _expect_equal(api.get_order(db, "E-ORDER-1")["status"], "paid", "status after paid")

        _expect_api_error(
            api, "ValidationError",
            lambda: api.create_order(db, "E-BAD", "SKU-E", 0, 100),
            "invalid create writes no event",
        )
        _expect_true(api.get_order(db, "E-BAD") is None, "invalid create must not insert order")
        _expect_equal(api.list_order_events(db, "E-BAD"), [], "invalid create must not write events")
    finally:
        db.close()
    return "append-only audit events verified (create + transitions + rollback)"


def check_r3_schema_inventory(ctx: CheckContext) -> str:
    backend = ctx.backend
    tables = _table_names(backend)
    for table in ("sku_inventory", "inventory_reservations"):
        _expect_true(table in tables, f"table {table} missing")
    inv_cols = _table_columns(backend, "sku_inventory")
    for name in ("sku_id", "available_qty", "reserved_qty", "updated_at"):
        _expect_true(name in inv_cols, f"sku_inventory missing column {name}")
        _expect_true(inv_cols[name]["notnull"], f"sku_inventory.{name} must be NOT NULL")
    _expect_equal(_primary_key_columns(backend, "sku_inventory"), ["sku_id"], "sku_inventory PK")

    res_cols = _table_columns(backend, "inventory_reservations")
    for name in (
        "reservation_id",
        "order_id",
        "sku_id",
        "qty",
        "status",
        "reserved_at",
        "released_at",
    ):
        _expect_true(name in res_cols, f"inventory_reservations missing column {name}")
    unique_sets = _unique_column_sets(backend, "inventory_reservations")
    _expect_true(
        ["order_id", "sku_id"] in unique_sets,
        f"inventory_reservations must UNIQUE(order_id, sku_id); got {unique_sets}",
    )
    index_sets = _index_column_sets(backend, "inventory_reservations")
    _expect_true(
        ["sku_id", "status"] in index_sets,
        f"inventory_reservations must index (sku_id, status); got {index_sets}",
    )
    fks = _foreign_keys(backend, "inventory_reservations")
    _expect_true(
        any(fk["from"] == "order_id" and fk["table"] == "orders" for fk in fks),
        f"inventory_reservations.order_id FK missing; got {fks}",
    )
    _expect_true(
        any(fk["from"] == "sku_id" and fk["table"] == "sku_inventory" for fk in fks),
        f"inventory_reservations.sku_id FK missing; got {fks}",
    )

    _expect_db_error(
        backend,
        "INSERT INTO sku_inventory (sku_id, available_qty, reserved_qty, updated_at) "
        "VALUES (?, ?, ?, ?)",
        ("SKU-NEG", -1, 0, "2026-01-01T00:00:00Z"),
        "sku_inventory CHECK available_qty >= 0",
    )
    _expect_db_error(
        backend,
        "INSERT INTO sku_inventory (sku_id, available_qty, reserved_qty, updated_at) "
        "VALUES (?, ?, ?, ?)",
        ("SKU-NEG2", 1, -1, "2026-01-01T00:00:00Z"),
        "sku_inventory CHECK reserved_qty >= 0",
    )
    backend.execute(
        "INSERT INTO orders (order_id, sku_id, qty, unit_price_cents, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("S-ORDER", "SKU-S", 1, 100, "pending", "2026-01-01T00:00:00Z"),
    )
    backend.execute(
        "INSERT INTO sku_inventory (sku_id, available_qty, reserved_qty, updated_at) "
        "VALUES (?, ?, ?, ?)",
        ("SKU-S", 5, 0, "2026-01-01T00:00:00Z"),
    )
    insert_res = (
        "INSERT INTO inventory_reservations "
        "(reservation_id, order_id, sku_id, qty, status, reserved_at, released_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)"
    )
    _expect_db_error(
        backend, insert_res, ("R-BAD", "S-ORDER", "SKU-S", 0, "reserved", "2026-01-01T00:00:00Z", None),
        "inventory_reservations CHECK qty > 0",
    )
    _expect_db_error(
        backend, insert_res, ("R-BAD2", "S-ORDER", "SKU-S", 1, "bogus", "2026-01-01T00:00:00Z", None),
        "inventory_reservations CHECK status enum",
    )
    backend.execute(
        insert_res, ("R-1", "S-ORDER", "SKU-S", 1, "reserved", "2026-01-01T00:00:00Z", None)
    )
    _expect_db_error(
        backend, insert_res, ("R-2", "S-ORDER", "SKU-S", 1, "reserved", "2026-01-01T00:00:00Z", None),
        "inventory_reservations UNIQUE(order_id, sku_id)",
    )
    return "sku_inventory / inventory_reservations schema + constraints verified"


def check_r3_inventory_lifecycle(ctx: CheckContext) -> str:
    api = ctx.api()
    db = ctx.connect()
    try:
        seeded = api.seed_inventory(db, "SKU-R3", 10, updated_at="2026-01-01T00:00:00Z")
        _expect_equal((seeded["available_qty"], seeded["reserved_qty"]), (10, 0), "seeded stock")
        reseeded = api.seed_inventory(db, "SKU-R3", 999, updated_at="2026-01-02T00:00:00Z")
        _expect_equal(reseeded["available_qty"], 10, "seed_inventory must be idempotent")

        api.create_order(db, "R3-A", "SKU-R3", 4, 250, created_at="2026-01-03T00:00:00Z")
        api.transition_order(db, "R3-A", "paid", actor="u1", occurred_at="2026-01-03T00:01:00Z")
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (6, 4), "stock after pay A")
        reservation = api.get_reservation(db, "R3-A", "SKU-R3")
        _expect_equal(reservation["status"], "reserved", "reservation A status")
        _expect_equal(reservation["qty"], 4, "reservation A qty")

        _expect_api_error(
            api, "ReservationConflictError",
            lambda: api.reserve_inventory(db, "R3-A", "SKU-R3", 4),
            "duplicate reservation",
        )
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (6, 4), "stock after duplicate")

        api.create_order(db, "R3-B", "SKU-R3", 7, 100, created_at="2026-01-03T00:02:00Z")
        _expect_api_error(
            api, "InsufficientStockError",
            lambda: api.transition_order(db, "R3-B", "paid", actor="u1"),
            "insufficient stock",
        )
        _expect_equal(api.get_order(db, "R3-B")["status"], "pending", "B stays pending")
        _expect_equal(len(api.list_order_events(db, "R3-B")), 1, "B writes no event on failure")
        _expect_true(api.get_reservation(db, "R3-B", "SKU-R3") is None, "B has no reservation")
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (6, 4), "stock after failure")

        api.create_order(db, "R3-C", "SKU-R3", 3, 200, created_at="2026-01-03T00:03:00Z")
        api.transition_order(db, "R3-C", "paid", actor="u2", occurred_at="2026-01-03T00:04:00Z")
        api.transition_order(db, "R3-C", "shipped", actor="u2", occurred_at="2026-01-03T00:05:00Z")
        _expect_api_error(
            api, "InvalidTransitionError",
            lambda: api.transition_order(db, "R3-C", "cancelled"),
            "shipped -> cancelled with stock",
        )
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (3, 7), "stock after C paid")

        api.transition_order(db, "R3-A", "cancelled", actor="u1", occurred_at="2026-01-03T00:06:00Z")
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (7, 3), "stock after cancel A")
        released = api.get_reservation(db, "R3-A", "SKU-R3")
        _expect_equal(released["status"], "released", "reservation A released")
        _expect_equal(released["released_at"], "2026-01-03T00:06:00Z", "released_at timestamp")
        _expect_api_error(
            api, "ReservationConflictError",
            lambda: api.release_inventory(db, "R3-A", "SKU-R3"),
            "double release",
        )
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (7, 3), "stock after double release")

        api.transition_order(db, "R3-B", "cancelled", actor="u1")
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (7, 3), "pending cancel no stock")

        api.create_order(db, "R3-D", "SKU-R3", 2, 300)
        api.reserve_inventory(db, "R3-D", "SKU-R3", 2)
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (5, 5), "standalone reserve")
        api.release_inventory(db, "R3-D", "SKU-R3")
        inv = api.get_inventory(db, "SKU-R3")
        _expect_equal((inv["available_qty"], inv["reserved_qty"]), (7, 3), "standalone release")
        _expect_api_error(
            api, "ValidationError",
            lambda: api.reserve_inventory(db, "R3-D", "SKU-R3", 5),
            "reserve qty mismatch",
        )
    finally:
        db.close()
    return "inventory reserve/release/idempotency/atomic-rollback verified"


def check_r3_concurrent_no_oversell(ctx: CheckContext) -> str:
    api = ctx.api()
    dsn = ctx.api_dsn
    setup_db = ctx.connect()
    try:
        api.seed_inventory(setup_db, "SKU-CONC", 100, updated_at="2026-01-01T00:00:00Z")
        order_ids = [f"CONC-{index:02d}" for index in range(1, 13)]
        for order_id in order_ids:
            api.create_order(
                setup_db, order_id, "SKU-CONC", 15, 100, created_at="2026-01-02T00:00:00Z"
            )
    finally:
        setup_db.close()

    workers = len(order_ids)
    barrier = Barrier(workers)

    def attempt(order_id: str) -> tuple[str, str, str]:
        db = api.db.connect(dsn)
        try:
            barrier.wait(timeout=30)
            try:
                api.transition_order(
                    db, order_id, "paid", actor=f"worker-{order_id}",
                    occurred_at="2026-01-02T01:00:00Z",
                )
                return order_id, "paid", ""
            except Exception as exc:
                return order_id, "error", type(exc).__name__
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(attempt, order_ids))

    paid_ids = [order_id for order_id, status, _ in outcomes if status == "paid"]
    failed = [(order_id, name) for order_id, status, name in outcomes if status == "error"]
    _expect_equal(len(paid_ids), 6, f"exactly 6 orders fit stock 100 (got {outcomes})")
    _expect_true(
        all(name == "InsufficientStockError" for _, name in failed),
        f"all failures must be InsufficientStockError; got {failed}",
    )

    check_db = ctx.connect()
    try:
        inv = api.get_inventory(check_db, "SKU-CONC")
        _expect_equal(
            (inv["available_qty"], inv["reserved_qty"]),
            (10, 90),
            "available + reserved invariant after concurrency",
        )
        _expect_true(
            inv["available_qty"] >= 0 and inv["reserved_qty"] >= 0,
            "no negative stock",
        )
        reserved_orders = []
        for order_id in order_ids:
            order = api.get_order(check_db, order_id)
            events = api.list_order_events(check_db, order_id)
            reservation = api.get_reservation(check_db, order_id, "SKU-CONC")
            if order_id in paid_ids:
                _expect_equal(order["status"], "paid", f"{order_id} status")
                _expect_equal(len(events), 2, f"{order_id} event count")
                _expect_true(
                    reservation is not None and reservation["status"] == "reserved",
                    f"{order_id} reservation missing",
                )
                reserved_orders.append(order_id)
            else:
                _expect_equal(order["status"], "pending", f"{order_id} failed status")
                _expect_equal(len(events), 1, f"{order_id} failed event count")
                _expect_true(reservation is None, f"{order_id} failed order has reservation")
        _expect_equal(len(reserved_orders), 6, "reservation count")
    finally:
        check_db.close()
    return f"12 concurrent pays: 6 succeeded, 6 InsufficientStockError, available=10 reserved=90"


def check_migrations_rollback(ctx: CheckContext) -> str:
    if not ctx.migrations:
        _fail("no migrations to roll back")
    missing_down = [item["up"].name for item in ctx.migrations if not item["down_exists"]]
    if missing_down:
        _fail(f"migration missing matching down file: {missing_down}")
    for item in reversed(ctx.migrations):
        ctx.backend.apply_file(item["down"])
    tables = _table_names(ctx.backend)
    _expect_equal(
        tables,
        {"orders"},
        f"after rolling back all migrations only skeleton orders should remain; got {sorted(tables)}",
    )
    columns = _table_columns(ctx.backend, "orders")
    _expect_equal(list(columns), ["order_id"], "orders skeleton columns after rollback")
    return f"rolled back {len(ctx.migrations)} migrations to init.sql skeleton"


CheckFn = Callable[[CheckContext], str]


@dataclass(frozen=True)
class CheckSpec:
    name: str
    round: int
    fn: CheckFn


CHECKS: list[CheckSpec] = [
    CheckSpec("r1_migrations_present", 1, check_r1_migrations_present),
    CheckSpec("r1_schema_orders", 1, check_r1_schema_orders),
    CheckSpec("r1_order_lifecycle", 1, check_r1_order_lifecycle),
    CheckSpec("r2_schema_order_events", 2, check_r2_schema_order_events),
    CheckSpec("r2_audit_events", 2, check_r2_audit_events),
    CheckSpec("r3_schema_inventory", 3, check_r3_schema_inventory),
    CheckSpec("r3_inventory_lifecycle", 3, check_r3_inventory_lifecycle),
    CheckSpec("r3_concurrent_no_oversell", 3, check_r3_concurrent_no_oversell),
    CheckSpec("migrations_rollback", 3, check_migrations_rollback),
]


def run_checks(
    submission_dir: Path,
    *,
    backend_kind: str = "sqlite",
    admin_dsn: str | None = None,
    max_round: int = 3,
) -> list[CheckResult]:
    from grader.local_fallback import make_backend

    submission_dir = Path(submission_dir)
    migrations = discover_migrations(submission_dir)
    results: list[CheckResult] = []
    for spec in CHECKS:
        if spec.round > max_round:
            continue
        backend = make_backend(backend_kind, admin_dsn)
        detail = ""
        passed = False
        try:
            backend.start()
            backend.apply_file(INIT_SQL)
            migration_error: Exception | None = None
            for item in migrations:
                try:
                    backend.apply_file(item["up"])
                except Exception as exc:
                    migration_error = exc
                    break
            if migration_error is not None:
                detail = (
                    f"migration apply failed: "
                    f"{type(migration_error).__name__}: {migration_error}"
                )
            else:
                ctx = CheckContext(submission_dir, backend, migrations)
                detail = spec.fn(ctx)
                passed = True
        except SubmissionError as exc:
            detail = str(exc)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
        finally:
            backend.close()
        results.append(CheckResult(spec.name, spec.round, passed, detail))
    return results
