-- 虚构种子数据：200 个商品 / 20,000 个用户 / 50,000 个订单 / 100,000 条订单明细
-- 全部由确定性公式生成，不含任何真实生产数据、个人信息或凭证。
-- 订单金额 total_cents 恒等于其两条明细之和（seed 保证数据一致性）。

INSERT INTO products (id, sku, name, category)
WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM seq WHERE i < 200)
SELECT i,
       'SKU-' || printf('%03d', i),
       '虚构商品 ' || printf('%03d', i),
       CASE i % 4 WHEN 0 THEN 'electronics' WHEN 1 THEN 'books' WHEN 2 THEN 'home' ELSE 'outdoor' END
FROM seq;

INSERT INTO users (id, name, email, tier)
WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM seq WHERE i < 20000)
SELECT i,
       '测试用户' || printf('%05d', i),
       'user' || printf('%05d', i) || '@example.test',
       CASE i % 3 WHEN 0 THEN 'free' WHEN 1 THEN 'pro' ELSE 'enterprise' END
FROM seq;

INSERT INTO orders (id, user_id, status, total_cents, created_at)
WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM seq WHERE i < 50000)
SELECT i,
       ((i * 7919) % 20000) + 1,
       CASE i % 10
         WHEN 0 THEN 'cancelled'
         WHEN 1 THEN 'pending'
         WHEN 2 THEN 'shipped'
         WHEN 3 THEN 'shipped'
         ELSE 'paid'
       END,
       (1000 + (i * 13) % 5000) + (500 + (i * 29) % 3000) * (1 + (i % 3)),
       strftime('%Y-%m-%dT%H:%M:%SZ', '2025-01-01', '+' || ((i * 2654435761) % 30000000) || ' seconds')
FROM seq;

INSERT INTO order_items (id, order_id, product_id, quantity, unit_cents)
WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM seq WHERE i < 50000)
SELECT (i - 1) * 2 + 1, i, ((i * 7) % 200) + 1, 1, 1000 + (i * 13) % 5000 FROM seq
UNION ALL
SELECT (i - 1) * 2 + 2, i, ((i * 11) % 200) + 1, 1 + (i % 3), 500 + (i * 29) % 3000 FROM seq;
