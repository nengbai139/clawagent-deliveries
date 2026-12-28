-- 缺陷版迁移（故意不完整）：只建了空的 audit_logs 占位表，
-- 缺少 ledger_entries 审计列、sessions.token_hash 与幂等唯一索引。
BEGIN;
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note TEXT
);
COMMIT;