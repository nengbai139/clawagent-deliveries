-- 回滚 Round 1：恢复 env/init.sql 的 orders 骨架。
DROP INDEX idx_orders_status;
DROP INDEX idx_orders_sku_id;
DROP TABLE orders;

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY
);
