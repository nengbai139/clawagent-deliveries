-- 回滚迁移（down）：与 up.sql 对称，恢复到初始 schema
BEGIN;
DROP INDEX IF EXISTS ux_ledger_idempotency;
DROP TABLE IF EXISTS audit_logs;
ALTER TABLE ledger_entries DROP COLUMN action;
ALTER TABLE ledger_entries DROP COLUMN ip_hash;
ALTER TABLE ledger_entries DROP COLUMN created_by;
ALTER TABLE sessions DROP COLUMN token_hash;
COMMIT;