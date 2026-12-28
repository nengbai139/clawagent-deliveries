-- 安全加固迁移（up）：审计列 + 幂等唯一索引 + 会话令牌哈希列 + 审计日志表
BEGIN;
ALTER TABLE ledger_entries ADD COLUMN created_by TEXT NOT NULL DEFAULT 'legacy';
ALTER TABLE ledger_entries ADD COLUMN ip_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE ledger_entries ADD COLUMN action TEXT NOT NULL DEFAULT 'ledger_entry';
CREATE UNIQUE INDEX IF NOT EXISTS ux_ledger_idempotency
    ON ledger_entries(idempotency_key) WHERE idempotency_key IS NOT NULL;
ALTER TABLE sessions ADD COLUMN token_hash TEXT;
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    ip_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
COMMIT;