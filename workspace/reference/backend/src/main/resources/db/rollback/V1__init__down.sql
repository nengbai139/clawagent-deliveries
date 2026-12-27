DROP TABLE IF EXISTS renewal_records;
DROP TABLE IF EXISTS renewal_orders;
DROP TABLE IF EXISTS members;
-- 回滚到空库后需要能重新迁移；历史表一并清除，避免 Flyway 认为版本 2 已经应用。
DROP TABLE IF EXISTS flyway_schema_history;
