-- V2: 虚构种子数据（全部为测试造数，不含真实生产数据、账号或凭证）
-- 可重复执行：ON CONFLICT DO NOTHING 保证幂等。
BEGIN;

INSERT INTO accounts (account_id, owner_name, currency, balance_cents)
VALUES
    ('ACC-1001', '虚构商户甲', 'CNY', 0),
    ('ACC-1002', '虚构商户乙', 'CNY', 0),
    ('ACC-1003', '虚构商户丙', 'CNY', 0)
ON CONFLICT (account_id) DO NOTHING;

INSERT INTO orders (order_id, account_id, amount_cents, currency, status)
VALUES
    ('ORD-2001', 'ACC-1001', 10000, 'CNY', 'pending'),
    ('ORD-2002', 'ACC-1001', 25000, 'CNY', 'pending'),
    ('ORD-2003', 'ACC-1002', 5000,  'CNY', 'pending'),
    ('ORD-2004', 'ACC-1002', 7500,  'CNY', 'pending'),
    ('ORD-2005', 'ACC-1003', 30000, 'CNY', 'pending'),
    ('ORD-2006', 'ACC-1003', 1500,  'CNY', 'pending')
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO schema_migrations (version)
VALUES ('V2__seed_data')
ON CONFLICT (version) DO NOTHING;

COMMIT;
