-- V2：余额/流水索引
-- 为「按账户 + 期间查最近流水」提供 (account_no, period, created_at DESC,
-- entry_id DESC) 联合索引，查询可直接走索引有序扫描 + LIMIT。
-- migrate:up
CREATE INDEX idx_ledger_entry_period ON ledger_entry (period);
CREATE INDEX idx_ledger_entry_account_period_created
    ON ledger_entry (account_no, period, created_at DESC, entry_id DESC);

-- migrate:down
DROP INDEX IF EXISTS idx_ledger_entry_account_period_created;
DROP INDEX IF EXISTS idx_ledger_entry_period;
