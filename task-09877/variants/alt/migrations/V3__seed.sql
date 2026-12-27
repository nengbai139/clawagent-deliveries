-- 变体实现 V3：另一套种子数据（不同 SKU / 订单号 / 库存），满足题面种子约束。

INSERT INTO products (sku, name, price_cents, stock, active, created_at) VALUES
    ('P-101', '再生纸笔记本', 1500, 22, TRUE, '2024-03-01 09:00:00'),
    ('P-102', '黄铜书签', 2300, 33, TRUE, '2024-03-01 09:10:00'),
    ('P-103', '羊毛毡托盘', 3100, 44, TRUE, '2024-03-01 09:20:00'),
    ('P-104', '竹制手机支架', 1200, 58, TRUE, '2024-03-01 09:30:00');

INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) VALUES
    ('SO-2025-2001', '李然', '13300002001', 5300, 'PENDING', '2024-03-02 10:00:00');
INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) VALUES
    ((SELECT id FROM orders WHERE order_no = 'SO-2025-2001'), (SELECT id FROM products WHERE sku = 'P-102'), '黄铜书签', 2300, 1, 2300),
    ((SELECT id FROM orders WHERE order_no = 'SO-2025-2001'), (SELECT id FROM products WHERE sku = 'P-101'), '再生纸笔记本', 1500, 2, 3000);

INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) VALUES
    ('SO-2025-2002', '江南', '13300002002', 4300, 'PAID', '2024-03-04 15:30:00');
INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) VALUES
    ((SELECT id FROM orders WHERE order_no = 'SO-2025-2002'), (SELECT id FROM products WHERE sku = 'P-103'), '羊毛毡托盘', 3100, 1, 3100),
    ((SELECT id FROM orders WHERE order_no = 'SO-2025-2002'), (SELECT id FROM products WHERE sku = 'P-104'), '竹制手机支架', 1200, 1, 1200);
