-- 001_init.down.sql
DROP INDEX IF EXISTS idx_rules_active_channel;
DROP INDEX IF EXISTS idx_transactions_status;
DROP INDEX IF EXISTS idx_transactions_device;
DROP INDEX IF EXISTS idx_transactions_merchant;
DROP INDEX IF EXISTS idx_transactions_user_created;
DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS rules;
DROP TABLE IF EXISTS users;
