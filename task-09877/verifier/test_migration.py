import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import TASK_ROOT, start_ephemeral_server  # noqa: E402

LEGACY_SKUS = {"P-001", "P-002", "P-003", "P-004", "P-005"}
LEGACY_ORDERS = {
    "SO-2024-0001": dict(
        customer="陈晓", phone="13800000001", total=2560, status="PAID",
        sku="P-001", product="陶瓷马克杯", unit_price=1280, quantity=2, line_total=2560,
    ),
    "SO-2024-0002": dict(
        customer="林岚", phone="13900000002", total=2580, status="PENDING",
        sku="P-003", product="手冲咖啡豆", unit_price=2580, quantity=1, line_total=2580,
    ),
    "SO-2024-0003": dict(
        customer="周远", phone="13700000003", total=2970, status="PENDING",
        sku="P-002", product="棉麻购物袋", unit_price=990, quantity=3, line_total=2970,
    ),
    "SO-2024-0004": dict(
        customer="陈晓", phone="13800000001", total=1690, status="CANCELLED",
        sku="P-004", product="玻璃收纳罐", unit_price=1690, quantity=1, line_total=1690,
    ),
    "SO-2024-0005": dict(
        customer="赵敏", phone="13600000005", total=1260, status="SHIPPED",
        sku="P-001", product="陶瓷马克杯", unit_price=1260, quantity=1, line_total=1260,
    ),
    "SO-2024-0006": dict(
        customer="林岚", phone="13900000002", total=5160, status="PENDING",
        sku="P-003", product="手冲咖啡豆", unit_price=2580, quantity=2, line_total=5160,
    ),
}


def _flyway_versions(sql, db_url):
    rows = sql.query(
        db_url,
        "SELECT version, description, success FROM flyway_schema_history "
        "WHERE version IS NOT NULL ORDER BY installed_rank",
    )
    return rows


def test_deliverables_task_workspace_reference_verifier_present():
    required_files = [
        "TASK.md",
        "LICENSE.md",
        "docker-compose.yml",
        "workspace/README.md",
        "workspace/backend/pom.xml",
        "workspace/backend/mvnw",
        "workspace/backend/src/main/java/com/bench/shop/ShopApplication.java",
        "workspace/backend/src/main/resources/application.yml",
        "workspace/frontend/package.json",
        "workspace/frontend/vite.config.js",
        "workspace/frontend/src/components/ProductList.vue",
        "workspace/migrations/V1__init.sql",
        "migrations/V1__init.sql",
        "migrations/V2__migrate.sql",
        "migrations/V3__seed.sql",
        "migrations/README.md",
        "reference/README.md",
        "reference/backend/src/main/java/com/bench/shop/service/ProductService.java",
        "reference/frontend/src/components/ProductList.vue",
        "variants/alt/backend/src/main/java/com/bench/shop/service/ProductService.java",
        "verifier/conftest.py",
        "verifier/test_migration.py",
        "verifier/test_api.py",
        "verifier/test_ui.py",
        "verifier/perf_check.py",
        "verifier/ui/product_list.spec.js",
    ]
    missing = [rel for rel in required_files if not (TASK_ROOT / rel).is_file()]
    assert missing == [], f"deliverable files missing: {missing}"
    empty = [rel for rel in required_files if (TASK_ROOT / rel).stat().st_size == 0]
    assert empty == [], f"deliverable files empty: {empty}"
    task_text = (TASK_ROOT / "TASK.md").read_text()
    for keyword in ("重构迁移", "workspace", "参考解", "verifier", "验收"):
        assert keyword in task_text, f"TASK.md missing keyword {keyword!r}"


def test_license_declares_source_and_training_authorization():
    text = (TASK_ROOT / "LICENSE.md").read_text()
    for keyword in ("来源", "授权", "MIT License", "AI 模型训练", "评测", "改写",
                    "虚构", "无第三方", "凭证"):
        assert keyword in text, f"LICENSE.md missing declaration keyword {keyword!r}"


def test_flyway_history_applied_all_versions(migration_server, sql):
    rows = _flyway_versions(sql, migration_server.db_url)
    versions = [str(r["version"]) for r in rows]
    assert versions == ["1", "2", "3"], f"unexpected flyway history: {rows}"
    assert all(bool(r["success"]) for r in rows), f"failed migration present: {rows}"
    failed = sql.query(
        migration_server.db_url,
        "SELECT version, success FROM flyway_schema_history WHERE success = FALSE",
    )
    assert failed == []


def test_schema_normalized_tables_columns_and_nullability(migration_server, sql):
    rows = sql.query(
        migration_server.db_url,
        "SELECT table_name, column_name, is_nullable FROM information_schema.columns "
        f"WHERE {sql.schema_filter('table_schema')}",
    )
    columns = {}
    nullable = {}
    for r in rows:
        table = str(r["table_name"]).lower()
        col = str(r["column_name"]).lower()
        columns.setdefault(table, set()).add(col)
        nullable[(table, col)] = str(r["is_nullable"]).upper()

    assert {"products", "orders", "order_items"}.issubset(columns), f"tables: {sorted(columns)}"

    expected_order_cols = {
        "id", "order_no", "customer_name", "customer_phone",
        "total_cents", "status", "created_at",
    }
    assert expected_order_cols.issubset(columns["orders"]), columns.get("orders")
    legacy_cols = {"product_id", "product_name", "unit_price_cents", "quantity"}
    assert legacy_cols.isdisjoint(columns["orders"]), (
        f"legacy denormalized columns still on orders: {legacy_cols & columns['orders']}"
    )

    expected_item_cols = {
        "id", "order_id", "product_id", "product_name",
        "unit_price_cents", "quantity", "line_total_cents",
    }
    assert expected_item_cols.issubset(columns["order_items"]), columns.get("order_items")
    for col in ("order_id", "product_id", "product_name",
                "unit_price_cents", "quantity", "line_total_cents"):
        assert nullable.get(("order_items", col)) == "NO", (
            f"order_items.{col} must be NOT NULL, got {nullable.get(('order_items', col))}"
        )


def test_constraints_fk_and_check_constraints_enforced(migration_server, sql):
    db_url = migration_server.db_url
    order_id = sql.scalar(db_url, "SELECT id FROM orders WHERE order_no = 'SO-2024-0001'")
    product_id = sql.scalar(db_url, "SELECT id FROM products WHERE sku = 'P-001'")
    assert order_id is not None and product_id is not None

    # CHECK：非法状态被拒
    sql.execute_expect_failure(
        db_url,
        "INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) "
        "VALUES ('BAD-STATUS-001', '测试', '13800000000', 100, 'BOGUS', CURRENT_TIMESTAMP)",
    )
    # CHECK：order_items 数量必须 > 0
    sql.execute_expect_failure(
        db_url,
        "INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) "
        f"VALUES ({order_id}, {product_id}, '陶瓷马克杯', 1280, 0, 0)",
    )
    # FK：order_id 必须存在于 orders
    sql.execute_expect_failure(
        db_url,
        "INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) "
        f"VALUES (99999999, {product_id}, '陶瓷马克杯', 1280, 1, 1280)",
    )
    # FK：product_id 必须存在于 products
    sql.execute_expect_failure(
        db_url,
        "INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) "
        f"VALUES ({order_id}, 99999999, '不存在商品', 1280, 1, 1280)",
    )

    fk_rows = sql.query(
        db_url,
        "SELECT table_name, constraint_name, constraint_type FROM information_schema.table_constraints "
        f"WHERE {sql.schema_filter('table_schema')}",
    )
    fks = [r for r in fk_rows
           if str(r["constraint_type"]).upper() == "FOREIGN KEY"
           and str(r["table_name"]).lower() == "order_items"]
    assert len(fks) >= 2, f"order_items must have >=2 foreign keys: {fk_rows}"


def test_required_indexes_exist(migration_server, sql):
    db_url = migration_server.db_url
    if sql.dialect == "mysql":
        rows = sql.query(
            db_url,
            "SELECT table_name AS table_name, index_name AS index_name, "
            "       column_name AS column_name, seq_in_index AS ordinal_position "
            "FROM information_schema.statistics "
            f"WHERE {sql.schema_filter('table_schema')} "
            "ORDER BY table_name, index_name, seq_in_index",
        )
    else:
        rows = sql.query(
            db_url,
            "SELECT i.table_name AS table_name, i.index_name AS index_name, "
            "       c.column_name AS column_name, c.ordinal_position AS ordinal_position "
            "FROM information_schema.indexes i "
            "JOIN information_schema.index_columns c "
            "  ON UPPER(c.index_schema) = UPPER(i.index_schema) "
            " AND UPPER(c.index_name) = UPPER(i.index_name) "
            "WHERE UPPER(i.table_schema) = 'PUBLIC' "
            "ORDER BY i.table_name, i.index_name, c.ordinal_position",
        )
    leading = set()
    for r in rows:
        if int(r["ordinal_position"]) == 1:
            leading.add((str(r["table_name"]).lower(), str(r["column_name"]).lower()))
    required = {
        ("order_items", "order_id"),
        ("order_items", "product_id"),
        ("orders", "created_at"),
    }
    assert required.issubset(leading), f"missing leading indexes: {required - leading}; found={sorted(leading)}"


def test_legacy_orders_backfilled_without_loss_or_duplication(migration_server, sql):
    rows = sql.query(
        migration_server.db_url,
        "SELECT o.order_no AS order_no, o.customer_name AS customer_name, "
        "       o.customer_phone AS customer_phone, o.total_cents AS total_cents, "
        "       o.status AS status, i.product_id AS product_id, "
        "       i.product_name AS item_product_name, i.unit_price_cents AS unit_price_cents, "
        "       i.quantity AS quantity, i.line_total_cents AS line_total_cents, "
        "       p.sku AS sku "
        "FROM orders o "
        "JOIN order_items i ON i.order_id = o.id "
        "JOIN products p ON p.id = i.product_id "
        "ORDER BY o.id ASC, i.id ASC",
    )
    by_order = {}
    for r in rows:
        by_order.setdefault(r["order_no"], []).append(r)

    for order_no, expected in LEGACY_ORDERS.items():
        assert order_no in by_order, f"legacy order missing after migration: {order_no}"
        items = by_order[order_no]
        assert len(items) == 1, f"{order_no} should have exactly 1 backfilled item, got {len(items)}"
        row = items[0]
        assert row["customer_name"] == expected["customer"]
        assert row["customer_phone"] == expected["phone"]
        assert row["total_cents"] == expected["total"]
        assert row["status"] == expected["status"]
        assert row["sku"] == expected["sku"]
        assert row["item_product_name"] == expected["product"]
        assert row["unit_price_cents"] == expected["unit_price"]
        assert row["quantity"] == expected["quantity"]
        assert row["line_total_cents"] == expected["line_total"]


def test_all_order_totals_consistent_and_seed_requirements(migration_server, sql):
    db_url = migration_server.db_url

    mismatched_line = sql.query(
        db_url,
        "SELECT id FROM order_items WHERE line_total_cents <> unit_price_cents * quantity",
    )
    assert mismatched_line == [], f"inconsistent order_items lines: {mismatched_line}"

    groups = sql.query(
        db_url,
        "SELECT o.order_no AS order_no, o.total_cents AS total_cents, COUNT(i.id) AS item_count, "
        "       COALESCE(SUM(i.line_total_cents), 0) AS item_sum "
        "FROM orders o LEFT JOIN order_items i ON i.order_id = o.id "
        "GROUP BY o.order_no, o.total_cents ORDER BY o.order_no",
    )
    by_no = {g["order_no"]: g for g in groups}
    assert set(LEGACY_ORDERS).issubset(by_no)
    for order_no, g in by_no.items():
        assert int(g["item_count"]) >= 1, f"{order_no} has no items"
        assert int(g["total_cents"]) == int(g["item_sum"]), (
            f"{order_no} total {g['total_cents']} != sum(items) {g['item_sum']}"
        )

    seed_multi = [
        order_no for order_no, g in by_no.items()
        if order_no not in LEGACY_ORDERS and int(g["item_count"]) >= 2
    ]
    assert len(seed_multi) >= 2, f"V3 must seed >=2 multi-item orders; got {seed_multi}"

    products = sql.query(db_url, "SELECT sku, stock, active FROM products ORDER BY id")
    new_active_in_range = [
        p for p in products
        if p["sku"] not in LEGACY_SKUS
        and bool(p["active"]) is True
        and 20 <= int(p["stock"]) <= 60
    ]
    assert len(new_active_in_range) >= 4, (
        f"V3 must seed >=4 new active products with stock 20..60; got {new_active_in_range}"
    )


def test_fresh_empty_db_migration_and_restart_idempotent(candidate, sql, tmp_path):
    base = tmp_path / "fresh-empty"
    first = start_ephemeral_server(candidate, base)
    try:
        versions_1 = [str(r["version"]) for r in _flyway_versions(sql, first.db_url)]
        orders_1 = sql.scalar(first.db_url, "SELECT COUNT(*) AS c FROM orders")
        products_1 = sql.scalar(first.db_url, "SELECT COUNT(*) AS c FROM products")
        items_1 = sql.scalar(first.db_url, "SELECT COUNT(*) AS c FROM order_items")
        db_url = first.db_url
    finally:
        first.stop()

    assert versions_1 == ["1", "2", "3"], f"fresh empty DB flyway versions: {versions_1}"
    assert int(orders_1) >= len(LEGACY_ORDERS) + 2
    assert int(products_1) >= len(LEGACY_SKUS) + 4
    assert int(items_1) >= len(LEGACY_ORDERS) + 4

    second = start_ephemeral_server(candidate, base)
    try:
        versions_2 = [str(r["version"]) for r in _flyway_versions(sql, second.db_url)]
        orders_2 = sql.scalar(second.db_url, "SELECT COUNT(*) AS c FROM orders")
        products_2 = sql.scalar(second.db_url, "SELECT COUNT(*) AS c FROM products")
        items_2 = sql.scalar(second.db_url, "SELECT COUNT(*) AS c FROM order_items")
    finally:
        second.stop()

    assert versions_2 == versions_1, "restart on same DB must not re-run migrations"
    assert (orders_2, products_2, items_2) == (orders_1, products_1, items_1), (
        "restart must not duplicate seed/backfill data"
    )
