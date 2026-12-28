-- 回滚 Round 3：先删引用方再删库存表。
DROP INDEX idx_reservations_sku_status;
DROP TABLE inventory_reservations;
DROP TABLE sku_inventory;
