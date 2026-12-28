-- Revert V2 security hardening migration.
ALTER TABLE orders ADD COLUMN pii_phone TEXT;
ALTER TABLE orders DROP CONSTRAINT IF EXISTS chk_orders_amount_nonnegative;
ALTER TABLE inventory DROP CONSTRAINT IF EXISTS chk_inventory_stock_nonnegative;
DROP INDEX IF EXISTS idx_inventory_order_stock;
DROP INDEX IF EXISTS idx_orders_buyer_id;
ALTER TABLE orders DROP COLUMN IF EXISTS payment_signature_verified;
