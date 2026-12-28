-- 全部为虚构种子数据，不含任何真实生产数据、个人信息或凭证。
INSERT INTO accounts (id, owner_name, balance_cents, status) VALUES
    ('ACC-001', '张三（虚构）', 100000, 'active'),
    ('ACC-002', '李四（虚构）', 250000, 'active'),
    ('ACC-003', '王五（虚构）', 50000, 'disabled');

INSERT INTO ledger_entries (acct_id, amount_cents, memo, idempotency_key) VALUES
    ('ACC-001', 1200, '种子流水-虚构', 'seed-001'),
    ('ACC-002', 3400, '种子流水-虚构', 'seed-002');