-- Round 2：订单状态迁移的追加式审计事件表。
CREATE TABLE order_events (
    order_id TEXT NOT NULL REFERENCES orders (order_id) ON DELETE CASCADE,
    event_seq INTEGER NOT NULL CHECK (event_seq >= 1),
    from_status TEXT CHECK (from_status IS NULL OR from_status IN ('pending', 'paid', 'shipped', 'cancelled')),
    to_status TEXT NOT NULL CHECK (to_status IN ('pending', 'paid', 'shipped', 'cancelled')),
    actor TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    PRIMARY KEY (order_id, event_seq)
);

CREATE INDEX idx_order_events_order_occurred ON order_events (order_id, occurred_at);
