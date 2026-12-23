-- V1: 遗留（去规范化）表结构 + 遗留数据快照。
-- orders 每行只能放一个商品，商品名称/单价被冗余在订单行里。
-- 本文件既用于初始 workspace 的「迁移前」状态，也是完整迁移链的第一环。

CREATE TABLE products (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    sku VARCHAR(32) NOT NULL,
    name VARCHAR(128) NOT NULL,
    price_cents INT NOT NULL,
    stock INT NOT NULL DEFAULT 0,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_products_sku UNIQUE (sku),
    CONSTRAINT ck_products_price CHECK (price_cents >= 0),
    CONSTRAINT ck_products_stock CHECK (stock >= 0)
);

CREATE TABLE orders (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_no VARCHAR(32) NOT NULL,
    customer_name VARCHAR(64) NOT NULL,
    customer_phone VARCHAR(32) NOT NULL,
    product_id BIGINT NOT NULL,
    product_name VARCHAR(128) NOT NULL,
    unit_price_cents INT NOT NULL,
    quantity INT NOT NULL,
    total_cents INT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_orders_order_no UNIQUE (order_no)
);

-- 遗留数据快照（全部为虚构数据）：单商品订单，其中包含历史单价与遗留状态 NEW。
INSERT INTO products (sku, name, price_cents, stock, active, created_at) VALUES
    ('P-001', '陶瓷马克杯', 1280, 40, TRUE,  '2024-01-01 09:00:00'),
    ('P-002', '棉麻购物袋', 990, 35, TRUE,   '2024-01-01 09:05:00'),
    ('P-003', '手冲咖啡豆', 2580, 25, TRUE,  '2024-01-01 09:10:00'),
    ('P-004', '玻璃收纳罐', 1690, 18, TRUE,  '2024-01-01 09:15:00'),
    ('P-005', '旧款帆布包', 1990, 30, FALSE, '2024-01-01 09:20:00');

INSERT INTO orders (order_no, customer_name, customer_phone, product_id, product_name, unit_price_cents, quantity, total_cents, status, created_at) VALUES
    ('SO-2024-0001', '陈晓', '13800000001', (SELECT id FROM products WHERE sku = 'P-001'), '陶瓷马克杯', 1280, 2, 2560, 'PAID',      '2024-01-02 10:00:00'),
    ('SO-2024-0002', '林岚', '13900000002', (SELECT id FROM products WHERE sku = 'P-003'), '手冲咖啡豆', 2580, 1, 2580, 'NEW',       '2024-01-03 11:30:00'),
    ('SO-2024-0003', '周远', '13700000003', (SELECT id FROM products WHERE sku = 'P-002'), '棉麻购物袋', 990, 3, 2970,  'PENDING',   '2024-01-04 08:15:00'),
    ('SO-2024-0004', '陈晓', '13800000001', (SELECT id FROM products WHERE sku = 'P-004'), '玻璃收纳罐', 1690, 1, 1690, 'CANCELLED', '2024-01-05 15:45:00'),
    ('SO-2024-0005', '赵敏', '13600000005', (SELECT id FROM products WHERE sku = 'P-001'), '陶瓷马克杯', 1260, 1, 1260, 'SHIPPED',   '2024-01-06 12:00:00'),
    ('SO-2024-0006', '林岚', '13900000002', (SELECT id FROM products WHERE sku = 'P-003'), '手冲咖啡豆', 2580, 2, 5160, 'NEW',       '2024-01-07 17:20:00');
