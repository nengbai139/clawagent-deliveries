-- 002_add_audit.down.sql
DROP INDEX IF EXISTS idx_audit_logs_version;
DROP INDEX IF EXISTS idx_audit_logs_user;
DROP INDEX IF EXISTS idx_audit_logs_txn;
DROP TABLE IF EXISTS audit_logs;
ALTER TABLE transactions DROP COLUMN audit_version;
