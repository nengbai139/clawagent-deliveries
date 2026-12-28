-- 回滚 Round 2：删除审计事件表。
DROP INDEX idx_order_events_order_occurred;
DROP TABLE order_events;
