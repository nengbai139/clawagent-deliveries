-- Round 1：在 orders 骨架上建立完整订单表（SQLite 与 PostgreSQL 通用写法）。
DROP TABLE orders;

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    sku_id TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK (qty > 0),
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled')),
    created_at TEXT NOT NULL
);

CREATE INDEX idx_orders_sku_id ON orders (sku_id);
CREATE INDEX idx_orders_status ON orders (status);
