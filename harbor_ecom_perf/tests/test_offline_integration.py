"""Offline integration tests for the Harbor ecom-perf task.

These tests exercise the real ``workspace/src/api/order.py`` and
``reference_solution/src/api/order.py`` code paths through FastAPI's
``TestClient`` without PostgreSQL, Redis, Docker or any network service:

* database: a SQLite file (in ``tmp_path``) with the same four-table contract;
* cache: ``fakeredis`` in binary mode, plus a small shim for the single Lua
  script in the reference solution (fakeredis has no Lua engine without lupa);
* PostgreSQL-specific SQL in the reference solution (``%s::uuid``,
  ``= ANY(%s::bigint[])``, ``INSERT ... VALUES %s`` via ``execute_values``) is
  translated to equivalent SQLite statements by the tiny DB-API shim below.

The goal is a deterministic, self-contained reproduction of the correctness
behaviour (success path, cache warm/hit, stock decrement, duplicate 409 with
Redis rollback, DB failure rollback, validation errors), while the full load
grading still runs against real PostgreSQL 16 + Redis 7.
"""
from __future__ import annotations

import importlib
import re
import shutil
import sqlite3
import sys
import types
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, List, Optional, Tuple
from uuid import UUID, uuid4

import fakeredis
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

HARBOR_ROOT = Path(__file__).resolve().parents[1]
if str(HARBOR_ROOT) not in sys.path:
    sys.path.insert(0, str(HARBOR_ROOT))


def _import_psycopg2():
    """Return real psycopg2, or a minimal import stub in a bare offline env."""
    try:
        import psycopg2  # type: ignore

        return psycopg2
    except ImportError:
        module = types.ModuleType("psycopg2")

        class IntegrityError(Exception):
            pass

        module.IntegrityError = IntegrityError  # type: ignore[attr-defined]
        extras = types.ModuleType("psycopg2.extras")

        def execute_values(*args, **kwargs):  # pragma: no cover - patched in test
            raise RuntimeError("psycopg2 stub: execute_values must be patched")

        extras.execute_values = execute_values  # type: ignore[attr-defined]
        module.extras = extras  # type: ignore[attr-defined]
        sys.modules.setdefault("psycopg2", module)
        sys.modules.setdefault("psycopg2.extras", extras)
        return module


_PSYCOPG2 = _import_psycopg2()


def price_cents_for(product_id: int) -> int:
    return 1000 + ((product_id * 137) % 5000)


SQLITE_DDL = """
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY,
    display_name TEXT NOT NULL,
    created_at TEXT
);
CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL,
    updated_at TEXT
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id CHAR(32) NOT NULL,
    user_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CONSTRAINT uk_orders_order_id UNIQUE (order_id)
);
CREATE TABLE order_items (
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id CHAR(32) NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    CONSTRAINT uq_order_items_order_product UNIQUE (order_id, product_id)
);
"""

INITIAL_STOCK = 10_000_000


def _create_sqlite_database(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SQLITE_DDL)
        conn.executemany(
            "INSERT INTO users (user_id, display_name) VALUES (?, ?)",
            [(uid, f"synthetic-user-{uid}") for uid in (1, 2, 3)],
        )
        conn.executemany(
            "INSERT INTO products (product_id, sku, name, price_cents, stock) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (pid, f"SKU-{pid:04d}", f"synthetic-product-{pid}", price_cents_for(pid), INITIAL_STOCK)
                for pid in (1, 2, 3)
            ],
        )
        conn.commit()
    finally:
        conn.close()


def _prepare_runtime(tmp_path: Path, target: str) -> Path:
    runtime_dir = tmp_path / f"runtime_{target}"
    shutil.copytree(HARBOR_ROOT / "workspace", runtime_dir)
    if target == "reference_solution":
        overlay = HARBOR_ROOT / "reference_solution"
        for source in overlay.rglob("*"):
            if source.is_file():
                destination = runtime_dir / source.relative_to(overlay)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
    return runtime_dir


@contextmanager
def _load_order_module(runtime_dir: Path) -> Iterator[Any]:
    """Import ``src.api.order`` from runtime_dir without leaking sys.modules."""
    saved_path = list(sys.path)
    saved_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "src" or name.startswith("src.")
    }
    for name in list(saved_modules):
        del sys.modules[name]
    sys.path.insert(0, str(runtime_dir))
    try:
        yield importlib.import_module("src.api.order")
    finally:
        sys.path[:] = saved_path
        for name in [n for n in list(sys.modules) if n == "src" or n.startswith("src.")]:
            del sys.modules[name]
        sys.modules.update(saved_modules)


class _UniqueViolation(_PSYCOPG2.IntegrityError):
    pgcode = "23505"

    def __init__(self, message: str):
        super().__init__(message)


class _OtherIntegrityError(_PSYCOPG2.IntegrityError):
    def __init__(self, message: str):
        super().__init__(message)


class _OfflineRedis(fakeredis.FakeRedis):
    """fakeredis plus Python emulation of the reference solution's Lua script.

    fakeredis without the optional ``lupa`` dependency has no EVAL command.
    The reference script does a two-phase check-then-HINCRBY over the product
    hash; this implements the same atomic semantics for the KEYS/ARGV contract.
    """

    _DECREMENT_SCRIPT_MARKERS = ("HGET", "tonumber(value) < 1", "HINCRBY")

    def eval(self, script, numkeys, *keys_and_args):  # type: ignore[override]
        script_text = script.decode() if isinstance(script, (bytes, bytearray)) else script
        if all(marker in script_text for marker in self._DECREMENT_SCRIPT_MARKERS):
            keys = keys_and_args[:numkeys]
            args = keys_and_args[numkeys:]
            if len(keys) != 1:
                raise ValueError("offline Lua shim expects exactly one key")

            def field_name(raw_arg) -> str:
                text = raw_arg.decode() if isinstance(raw_arg, (bytes, bytearray)) else str(raw_arg)
                return f"stock:{text}"

            hash_key = keys[0]
            for index, arg in enumerate(args, start=1):
                value = self.hget(hash_key, field_name(arg))
                if value is None or int(value) < 1:
                    return index
            for arg in args:
                self.hincrby(hash_key, field_name(arg), -1)
            return 0
        raise RuntimeError("offline Redis shim only emulates the stock-decrement script")


_TOKEN_RE = re.compile(r"=\s*ANY\(%s::bigint\[\]\)|%s::uuid|%s")


class _FakeCursor:
    def __init__(self, connection: sqlite3.Connection, log: List[Tuple[str, Any]]):
        self._connection = connection
        self._cursor = connection.cursor()
        self._log = log
        self.rowcount = -1

    @staticmethod
    def _normalize(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, UUID):
            return str(value)
        return value

    def execute(self, sql: str, params: Optional[Any] = None):
        raw_params = tuple(params or ())
        try:
            if "UPDATE products p" in sql and "FROM (" in sql:
                product_ids = list(raw_params[0])
                placeholders = ",".join("?" for _ in product_ids)
                adapted = (
                    "UPDATE products SET stock = stock - 1, "
                    "updated_at = CURRENT_TIMESTAMP "
                    f"WHERE product_id IN ({placeholders}) AND stock >= 1"
                )
                adapted_params = [self._normalize(pid) for pid in product_ids]
            elif "%s" not in sql:
                adapted = sql
                adapted_params = [self._normalize(value) for value in raw_params]
            else:
                adapted_params: List[Any] = []
                index = 0

                def replace(match: re.Match) -> str:
                    nonlocal index
                    token = match.group(0)
                    value = raw_params[index]
                    index += 1
                    if "ANY(" in token:
                        items = list(value)
                        adapted_params.extend(self._normalize(item) for item in items)
                        return "IN (" + ",".join("?" for _ in items) + ")"
                    adapted_params.append(self._normalize(value))
                    return "?"

                adapted = _TOKEN_RE.sub(replace, sql)
            self._log.append(("execute", sql))
            self._cursor.execute(adapted, adapted_params)
            self.rowcount = self._cursor.rowcount
            return self
        except sqlite3.IntegrityError as exc:
            error_cls = _UniqueViolation if "UNIQUE" in str(exc) else _OtherIntegrityError
            raise error_cls(str(exc)) from exc

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    def close(self) -> None:
        self._cursor.close()


class _FakeConnection:
    def __init__(self, db_path: Path, log: List[Tuple[str, Any]]):
        self._connection = sqlite3.connect(db_path, check_same_thread=False)
        self._log = log

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._connection, self._log)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


class _FakeEngine:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.log: List[Tuple[str, Any]] = []

    def raw_connection(self) -> _FakeConnection:
        return _FakeConnection(self.db_path, self.log)


def _fake_execute_values(cursor, sql, args_list, page_size=100, **kwargs):
    rows = list(args_list)
    if not rows:
        return
    for start in range(0, len(rows), max(1, page_size)):
        page = rows[start : start + page_size]
        row_placeholder = "(" + ",".join("?" for _ in page[0]) + ")"
        statement = re.sub(
            r"VALUES\s+%s",
            "VALUES " + ",".join(row_placeholder for _ in page),
            sql,
        )
        params: List[Any] = []
        for row in page:
            params.extend(cursor._normalize(value) for value in row)
        cursor.execute(statement, params)
    cursor._log.append(("execute_values", len(rows)))


def _query(db_path: Path, sql: str, params: Tuple[Any, ...] = ()) -> List[tuple]:
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


@contextmanager
def _offline_client(tmp_path: Path, target: str):
    db_path = tmp_path / f"{target}.sqlite"
    _create_sqlite_database(db_path)
    runtime_dir = _prepare_runtime(tmp_path, target)

    with _load_order_module(runtime_dir) as order_module:
        if target == "workspace":
            from sqlalchemy import create_engine
            from sqlalchemy.orm import sessionmaker

            sqlalchemy_engine = create_engine(
                f"sqlite+pysqlite:///{db_path}",
                connect_args={"check_same_thread": False},
                future=True,
            )
            session_local = sessionmaker(
                bind=sqlalchemy_engine,
                autoflush=False,
                expire_on_commit=False,
                future=True,
            )
            order_module.SessionLocal = session_local
            app = FastAPI()
            app.include_router(order_module.router)
            try:
                with TestClient(app) as client:
                    yield types.SimpleNamespace(
                        client=client,
                        db_path=db_path,
                        order_module=order_module,
                        redis_client=None,
                        fake_engine=None,
                    )
            finally:
                sqlalchemy_engine.dispose()
        else:
            redis_client = _OfflineRedis(decode_responses=False)
            fake_engine = _FakeEngine(db_path)
            order_module.engine = fake_engine
            order_module.get_raw_redis = lambda: redis_client
            order_module.execute_values = _fake_execute_values
            app = FastAPI()
            app.include_router(order_module.router)
            try:
                with TestClient(app) as client:
                    yield types.SimpleNamespace(
                        client=client,
                        db_path=db_path,
                        order_module=order_module,
                        redis_client=redis_client,
                        fake_engine=fake_engine,
                    )
            finally:
                pass


def _payload(order_id: str, product_ids: List[int], user_id: int = 1, **overrides) -> dict:
    amount = sum(price_cents_for(pid) for pid in product_ids)
    data = {
        "order_id": order_id,
        "user_id": user_id,
        "product_ids": product_ids,
        "amount_cents": amount,
    }
    data.update(overrides)
    return data


def _code(response) -> Optional[str]:
    body = response.json()
    detail = body.get("detail")
    if isinstance(detail, dict):
        return detail.get("code")
    if isinstance(detail, list):
        return "validation_error"
    return None


def test_workspace_offline_order_flow_without_external_services(tmp_path):
    """Real baseline endpoint (workspace/src/api/order.py) on SQLite only."""
    with _offline_client(tmp_path, "workspace") as harness:
        client = harness.client
        order_id = str(uuid4())
        response = client.post("/api/orders", json=_payload(order_id, [1, 2]))
        assert response.status_code == 201, response.text
        body = response.json()
        assert set(body) == {"order_id", "user_id", "product_ids", "amount_cents", "created_at"}
        assert body["order_id"] == order_id
        assert body["user_id"] == 1
        assert body["product_ids"] == [1, 2]
        assert body["amount_cents"] == price_cents_for(1) + price_cents_for(2)

        orders = _query(harness.db_path, "SELECT order_id, user_id, amount_cents FROM orders")
        items = _query(
            harness.db_path,
            "SELECT product_id, quantity, unit_price_cents FROM order_items ORDER BY product_id",
        )
        stock = dict(_query(harness.db_path, "SELECT product_id, stock FROM products"))
        assert len(orders) == 1 and orders[0][1] == 1
        assert orders[0][0] == UUID(order_id).hex
        assert items == [
            (1, 1, price_cents_for(1)),
            (2, 1, price_cents_for(2)),
        ]
        assert stock[1] == INITIAL_STOCK - 1
        assert stock[2] == INITIAL_STOCK - 1
        assert stock[3] == INITIAL_STOCK

        duplicate = client.post("/api/orders", json=_payload(order_id, [1, 2]))
        assert duplicate.status_code == 409
        assert _code(duplicate) == "order_already_exists"
        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 1
        assert dict(_query(harness.db_path, "SELECT product_id, stock FROM products")) == stock

        mismatch = client.post(
            "/api/orders",
            json=_payload(str(uuid4()), [1], amount_cents=price_cents_for(1) + 1),
        )
        assert mismatch.status_code == 422
        assert _code(mismatch) == "amount_mismatch"
        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 1

        unknown_user = client.post(
            "/api/orders", json=_payload(str(uuid4()), [1], user_id=999999)
        )
        assert unknown_user.status_code == 404
        assert _code(unknown_user) == "user_not_found"

        unknown_product = client.post(
            "/api/orders", json=_payload(str(uuid4()), [999999], amount_cents=1000)
        )
        assert unknown_product.status_code == 422
        assert _code(unknown_product) == "product_not_found"

        validation = client.post(
            "/api/orders",
            json={
                "order_id": str(uuid4()),
                "user_id": 1,
                "product_ids": [],
                "amount_cents": 0,
            },
        )
        assert validation.status_code == 422
        assert _code(validation) == "validation_error"

        conn = sqlite3.connect(harness.db_path)
        try:
            conn.execute("UPDATE products SET stock = 0 WHERE product_id = 1")
            conn.commit()
        finally:
            conn.close()
        insufficient = client.post("/api/orders", json=_payload(str(uuid4()), [1]))
        assert insufficient.status_code == 422
        assert _code(insufficient) == "insufficient_stock"
        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 1
        assert _query(harness.db_path, "SELECT stock FROM products WHERE product_id = 1")[0][0] == 0


def test_reference_offline_order_flow_cache_warm_and_hit(tmp_path):
    """Real optimized endpoint with fakeredis + SQLite; verifies cache hit."""
    with _offline_client(tmp_path, "reference_solution") as harness:
        client = harness.client
        redis_client = harness.redis_client
        order_id = str(uuid4())
        response = client.post("/api/orders", json=_payload(order_id, [1, 2]))
        assert response.status_code == 201, response.text
        body = response.json()
        assert set(body) == {"order_id", "user_id", "product_ids", "amount_cents", "created_at"}
        assert body["order_id"] == order_id
        assert body["product_ids"] == [1, 2]
        assert body["amount_cents"] == price_cents_for(1) + price_cents_for(2)

        items = _query(
            harness.db_path,
            "SELECT product_id, quantity, unit_price_cents FROM order_items ORDER BY product_id",
        )
        stock = dict(_query(harness.db_path, "SELECT product_id, stock FROM products"))
        assert items == [(1, 1, price_cents_for(1)), (2, 1, price_cents_for(2))]
        assert stock[1] == INITIAL_STOCK - 1 and stock[2] == INITIAL_STOCK - 1
        assert stock[3] == INITIAL_STOCK

        cached = redis_client.hgetall("ecom:products")
        assert int(cached[b"price:1"]) == price_cents_for(1)
        assert int(cached[b"stock:1"]) == INITIAL_STOCK - 1
        assert int(cached[b"stock:2"]) == INITIAL_STOCK - 1
        assert redis_client.get("ecom:user:1") == b"1"

        first_log = list(harness.fake_engine.log)
        user_selects = [sql for kind, sql in first_log if kind == "execute" and "FROM users" in sql]
        product_selects = [
            sql
            for kind, sql in first_log
            if kind == "execute" and "SELECT product_id, price_cents, stock FROM products" in sql
        ]
        bulk_inserts = [entry for entry in first_log if entry[0] == "execute_values"]
        assert len(user_selects) == 1
        assert len(product_selects) == 1
        assert bulk_inserts == [("execute_values", 2)]

        # Second order for a cached product must not touch users/products tables.
        second_order_id = str(uuid4())
        second = client.post("/api/orders", json=_payload(second_order_id, [1]))
        assert second.status_code == 201, second.text
        second_log = harness.fake_engine.log[len(first_log) :]
        assert not any(
            kind == "execute" and ("FROM users" in sql or "SELECT product_id, price_cents, stock" in sql)
            for kind, sql in second_log
        )
        assert _query(
            harness.db_path, "SELECT stock FROM products WHERE product_id = 1"
        )[0][0] == INITIAL_STOCK - 2
        assert int(redis_client.hget("ecom:products", "stock:1")) == INITIAL_STOCK - 2

        mismatch = client.post(
            "/api/orders",
            json=_payload(str(uuid4()), [1], amount_cents=price_cents_for(1) + 1),
        )
        assert mismatch.status_code == 422
        assert _code(mismatch) == "amount_mismatch"
        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 2

        unknown_user = client.post(
            "/api/orders", json=_payload(str(uuid4()), [1], user_id=999999)
        )
        assert unknown_user.status_code == 404
        assert _code(unknown_user) == "user_not_found"

        unknown_product = client.post(
            "/api/orders", json=_payload(str(uuid4()), [999999], amount_cents=1000)
        )
        assert unknown_product.status_code == 422
        assert _code(unknown_product) == "product_not_found"

        validation = client.post(
            "/api/orders",
            json={
                "order_id": str(uuid4()),
                "user_id": 1,
                "product_ids": [],
                "amount_cents": 0,
            },
        )
        assert validation.status_code == 422
        assert _code(validation) == "validation_error"

        conn = sqlite3.connect(harness.db_path)
        try:
            conn.execute("UPDATE products SET stock = 0 WHERE product_id = 3")
            conn.commit()
        finally:
            conn.close()
        redis_client.flushdb()
        insufficient = client.post("/api/orders", json=_payload(str(uuid4()), [3]))
        assert insufficient.status_code == 422
        assert _code(insufficient) == "insufficient_stock"
        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 2
        assert _query(
            harness.db_path, "SELECT stock FROM products WHERE product_id = 3"
        )[0][0] == 0
        assert int(redis_client.hget("ecom:products", "stock:3")) == 0


def test_reference_offline_duplicate_409_restores_redis_stock(tmp_path):
    with _offline_client(tmp_path, "reference_solution") as harness:
        client = harness.client
        redis_client = harness.redis_client
        payload = _payload(str(uuid4()), [1, 2])
        first = client.post("/api/orders", json=payload)
        assert first.status_code == 201, first.text

        duplicate = client.post("/api/orders", json=payload)
        assert duplicate.status_code == 409, duplicate.text
        assert _code(duplicate) == "order_already_exists"

        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 1
        assert _query(harness.db_path, "SELECT count(*) FROM order_items")[0][0] == 2
        stock = dict(_query(harness.db_path, "SELECT product_id, stock FROM products"))
        assert stock[1] == INITIAL_STOCK - 1
        assert stock[2] == INITIAL_STOCK - 1
        # Lua decremented Redis before the INSERT failed; rollback path restores it.
        assert int(redis_client.hget("ecom:products", "stock:1")) == INITIAL_STOCK - 1
        assert int(redis_client.hget("ecom:products", "stock:2")) == INITIAL_STOCK - 1


def test_reference_offline_db_failure_rolls_back_and_restores_redis(tmp_path):
    with _offline_client(tmp_path, "reference_solution") as harness:
        client = harness.client
        redis_client = harness.redis_client
        first = client.post("/api/orders", json=_payload(str(uuid4()), [1]))
        assert first.status_code == 201, first.text
        stock_before = _query(
            harness.db_path, "SELECT stock FROM products WHERE product_id = 1"
        )[0][0]
        redis_before = int(redis_client.hget("ecom:products", "stock:1"))
        assert stock_before == INITIAL_STOCK - 1 == redis_before

        def explode(*args, **kwargs):
            raise RuntimeError("injected offline failure after inventory decrement")

        harness.order_module.execute_values = explode
        with pytest.raises(RuntimeError, match="injected offline failure"):
            client.post("/api/orders", json=_payload(str(uuid4()), [1]))

        assert _query(harness.db_path, "SELECT count(*) FROM orders")[0][0] == 1
        assert _query(harness.db_path, "SELECT count(*) FROM order_items")[0][0] == 1
        assert _query(
            harness.db_path, "SELECT stock FROM products WHERE product_id = 1"
        )[0][0] == stock_before
        assert int(redis_client.hget("ecom:products", "stock:1")) == redis_before


def test_offline_grader_capacity_verdict_without_services():
    """Deterministic unit-level grader verdict for reference-like vs baseline-like rounds."""
    from grader import config
    from grader.checks.capacity_check import RoundSample, Thresholds, evaluate_rounds

    thresholds = Thresholds(
        p95_ms_limit=500.0,
        rps_min=800.0,
        error_rate_max_pct=0.1,
        rounds=5,
    )
    reference_like = [
        RoundSample(requests=4360, failures=0, p95_ms=140.0, rps=1088.0)
        for _ in range(5)
    ]
    baseline_like = [
        RoundSample(requests=350, failures=14, p95_ms=3200.0, rps=61.8)
        for _ in range(5)
    ]
    ref_result = evaluate_rounds(reference_like, thresholds)
    base_result = evaluate_rounds(baseline_like, thresholds)
    assert ref_result["passed"] is True
    assert base_result["passed"] is False
    assert all(not entry["passed"] for entry in base_result["aggregate"].values())
    assert config.thresholds_from_env().p95_ms_limit == thresholds.p95_ms_limit
