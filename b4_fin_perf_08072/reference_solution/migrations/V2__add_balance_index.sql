-- +migrate Up
DROP INDEX IF EXISTS idx_account_balances_account_id;
CREATE INDEX idx_ledger_entries_account_posted ON ledger_entries (account_id, posted_at DESC) INCLUDE (direction, amount_cents, fee_cents) WHERE status = 'posted';

-- +migrate Down
DROP INDEX IF EXISTS idx_ledger_entries_account_posted;
CREATE INDEX idx_account_balances_account_id ON account_balances (account_id);