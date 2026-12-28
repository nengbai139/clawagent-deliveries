-- V1 initial schema for the fictional e-commerce transaction exercise.
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    buyer_id TEXT NOT NULL,
    order_amount_cents BIGINT NOT NULL,
    status TEXT NOT NULL DEFAULT 'created',
    payment_signature TEXT,
    pii_phone TEXT,
    pii_phone_encrypted TEXT,
    version INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE inventory (
    order_id TEXT PRIMARY KEY REFERENCES orders(order_id) ON DELETE CASCADE,
    stock_quantity INTEGER NOT NULL,
    version INTEGER NOT NULL DEFAULT 0
);
