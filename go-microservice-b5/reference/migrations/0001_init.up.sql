CREATE TABLE orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no      TEXT    NOT NULL,
    customer_name TEXT    NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
    currency      TEXT    NOT NULL DEFAULT 'CNY',
    status        TEXT    NOT NULL DEFAULT 'pending',
    created_at    TEXT    NOT NULL
);

-- 唯一约束由数据库层兜底并发重复写入。
CREATE UNIQUE INDEX ux_orders_order_no ON orders(order_no);
CREATE INDEX idx_orders_created_at ON orders(created_at);
