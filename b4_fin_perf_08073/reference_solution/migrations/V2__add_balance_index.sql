-- V2：给按账户+期间查最近流水补联合索引（参考解）
-- migrate:up
DROP INDEX IF EXISTS idx_ledger_entry_period;
CREATE INDEX idx_ledger_entry_account_period_created
    ON ledger_entry (account_no, period, created_at DESC, entry_id DESC);

-- migrate:down
DROP INDEX IF EXISTS idx_ledger_entry_account_period_created;
