-- Deterministic synthetic seed data (no real users, orders or payment data).
-- 100 users, 200 products, 10,000,000 units of stock per product.
INSERT INTO users (user_id, display_name)
SELECT g, 'synthetic-user-' || g
FROM generate_series(1, 100) AS g
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO products (product_id, sku, name, price_cents, stock)
SELECT g,
       'SKU-' || lpad(g::text, 4, '0'),
       'synthetic-product-' || g,
       1000 + ((g * 137) % 5000),
       10000000
FROM generate_series(1, 200) AS g
ON CONFLICT (product_id) DO NOTHING;
