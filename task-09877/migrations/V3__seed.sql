-- V3: 迁移后结构的种子数据（全部为虚构数据）。
-- 至少 4 个新增 active 商品（stock 20..60），至少 2 张多明细订单。

INSERT INTO products (sku, name, price_cents, stock, active, created_at) VALUES
    ('P-006', '木质杯垫套装', 890, 45, TRUE, '2024-01-10 09:00:00'),
    ('P-007', '亚麻桌布', 3280, 30, TRUE, '2024-01-10 09:10:00'),
    ('P-008', '香薰蜡烛', 2180, 55, TRUE, '2024-01-10 09:20:00'),
    ('P-009', '不锈钢吸管组', 690, 60, TRUE, '2024-01-10 09:30:00');

INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) VALUES
    ('SO-2024-1001', '王磊', '13500001001', 3960, 'PENDING', '2024-02-01 09:30:00');

INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) VALUES
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1001'), (SELECT id FROM products WHERE sku = 'P-006'), '木质杯垫套装', 890, 2, 1780),
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1001'), (SELECT id FROM products WHERE sku = 'P-008'), '香薰蜡烛', 2180, 1, 2180);

INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) VALUES
    ('SO-2024-1002', '孙悦', '13400001002', 5350, 'PAID', '2024-02-03 14:20:00');

INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) VALUES
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1002'), (SELECT id FROM products WHERE sku = 'P-007'), '亚麻桌布', 3280, 1, 3280),
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1002'), (SELECT id FROM products WHERE sku = 'P-009'), '不锈钢吸管组', 690, 3, 2070);

INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) VALUES
    ('SO-2024-1003', '王磊', '13500001001', 6530, 'SHIPPED', '2024-02-05 16:45:00');

INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) VALUES
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1003'), (SELECT id FROM products WHERE sku = 'P-001'), '陶瓷马克杯', 1280, 1, 1280),
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1003'), (SELECT id FROM products WHERE sku = 'P-006'), '木质杯垫套装', 890, 1, 890),
    ((SELECT id FROM orders WHERE order_no = 'SO-2024-1003'), (SELECT id FROM products WHERE sku = 'P-008'), '香薰蜡烛', 2180, 2, 4360);
