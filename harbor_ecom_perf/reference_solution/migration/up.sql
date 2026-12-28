-- Harbor ecom-perf task schema (reference solution v2)
-- Same four-table contract as workspace/migration/up.sql, plus covering indexes
-- used by the hot write/read paths.
CREATE TABLE IF NOT EXISTS users (
    user_id      BIGINT PRIMARY KEY,
    display_name TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS products (
    product_id   BIGINT PRIMARY KEY,
    sku          TEXT NOT NULL UNIQUE,
    name         TEXT NOT NULL,
    price_cents  INTEGER NOT NULL CHECK (price_cents >= 0),
    stock        INTEGER NOT NULL CHECK (stock >= 0),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orders (
    id           BIGSERIAL PRIMARY KEY,
    order_id     UUID NOT NULL,
    user_id      BIGINT NOT NULL REFERENCES users(user_id),
    amount_cents BIGINT NOT NULL CHECK (amount_cents >= 0),
    status       TEXT NOT NULL DEFAULT 'created',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uk_orders_order_id UNIQUE (order_id)
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id          BIGSERIAL PRIMARY KEY,
    order_id         UUID NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    product_id       BIGINT NOT NULL REFERENCES products(product_id),
    quantity         INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents BIGINT NOT NULL CHECK (unit_price_cents >= 0),
    CONSTRAINT uq_order_items_order_product UNIQUE (order_id, product_id)
);

-- Reference-only indexes (safe to re-run).
CREATE INDEX IF NOT EXISTS idx_orders_user_created ON orders (user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON order_items (order_id);
