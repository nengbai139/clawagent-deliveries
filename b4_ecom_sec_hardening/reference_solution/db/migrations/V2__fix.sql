-- V2 security hardening migration.
-- Adds callback verification flag, ownership lookup indexes, integrity
-- constraints, and removes the legacy plaintext phone column.
ALTER TABLE orders ADD COLUMN payment_signature_verified BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX idx_orders_buyer_id ON orders (buyer_id);
CREATE INDEX idx_inventory_order_stock ON inventory (order_id, stock_quantity);
ALTER TABLE inventory ADD CONSTRAINT chk_inventory_stock_nonnegative CHECK (stock_quantity >= 0);
ALTER TABLE orders ADD CONSTRAINT chk_orders_amount_nonnegative CHECK (order_amount_cents >= 0);
ALTER TABLE orders DROP COLUMN pii_phone;
