-- 0001_init · 回滚（先删索引再删表）
DROP INDEX IF EXISTS idx_order_items_order_id_id;
DROP INDEX IF EXISTS idx_orders_user_id_created_at_id;
DROP INDEX IF EXISTS idx_orders_status_created_at_id;
DROP INDEX IF EXISTS idx_orders_created_at_id;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS products;
