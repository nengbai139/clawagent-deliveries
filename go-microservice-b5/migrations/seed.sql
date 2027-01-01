-- 全部为虚构种子数据（无真实客户/生产信息）。
INSERT INTO orders (order_no, customer_name, amount_cents, currency, status, created_at) VALUES
    ('ORD-SEED-0001', '虚构客户甲', 12800, 'CNY', 'pending', '2026-01-01T01:00:00Z'),
    ('ORD-SEED-0002', '虚构客户乙',  2599, 'CNY', 'pending', '2026-01-01T02:00:00Z'),
    ('ORD-SEED-0003', '虚构客户丙',  9900, 'USD', 'pending', '2026-01-01T03:00:00Z'),
    ('ORD-SEED-0004', '虚构客户丁',     0, 'CNY', 'pending', '2026-01-01T04:00:00Z'),
    ('ORD-SEED-0005', '虚构客户戊', 50000, 'CNY', 'pending', '2026-01-01T05:00:00Z');
