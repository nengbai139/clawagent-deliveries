-- +migrate Up
-- 2025-Q4 曾尝试给余额汇总加索引，但只建在了 account_balances(account_id) 上，
-- account_id 已经是主键，这个索引对账务汇总查询没有帮助。
CREATE INDEX idx_account_balances_account_id ON account_balances (account_id);