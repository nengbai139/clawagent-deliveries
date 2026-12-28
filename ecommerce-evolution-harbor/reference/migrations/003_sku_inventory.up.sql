-- Round 3：SKU 库存与订单预占记录（唯一约束 + 非负检查）。
CREATE TABLE sku_inventory (
    sku_id TEXT PRIMARY KEY,
    available_qty INTEGER NOT NULL CHECK (available_qty >= 0),
    reserved_qty INTEGER NOT NULL DEFAULT 0 CHECK (reserved_qty >= 0),
    updated_at TEXT NOT NULL
);

CREATE TABLE inventory_reservations (
    reservation_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
    sku_id TEXT NOT NULL REFERENCES sku_inventory (sku_id),
    qty INTEGER NOT NULL CHECK (qty > 0),
    status TEXT NOT NULL CHECK (status IN ('reserved', 'released')),
    reserved_at TEXT NOT NULL,
    released_at TEXT,
    UNIQUE (order_id, sku_id)
);

CREATE INDEX idx_reservations_sku_status ON inventory_reservations (sku_id, status);
