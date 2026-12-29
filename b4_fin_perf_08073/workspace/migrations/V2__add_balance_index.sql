-- V2：余额/流水索引（基线缺陷：只有 period 单列索引，缺少
-- (account_no, period, created_at DESC, entry_id DESC) 联合索引，
-- 按账户+期间查最近流水需要扫描整个期间的数据并在内存/临时空间排序）
-- migrate:up
CREATE INDEX idx_ledger_entry_period ON ledger_entry (period);

-- migrate:down
DROP INDEX IF EXISTS idx_ledger_entry_period;
