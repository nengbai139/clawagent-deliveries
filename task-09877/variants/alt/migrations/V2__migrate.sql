-- 变体实现 V2：等价但不同写法的迁移（不同约束/索引命名、不同语句顺序）。
-- 先规范化状态，再建表回填，最后删旧列。

UPDATE orders SET status = 'PENDING' WHERE status = 'NEW';

CREATE TABLE order_items (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    product_name VARCHAR(128) NOT NULL,
    unit_price_cents INT NOT NULL,
    quantity INT NOT NULL,
    line_total_cents INT NOT NULL,
    CONSTRAINT alt_fk_oi_order FOREIGN KEY (order_id) REFERENCES orders (id),
    CONSTRAINT alt_fk_oi_product FOREIGN KEY (product_id) REFERENCES products (id),
    CONSTRAINT alt_ck_oi_qty CHECK (quantity BETWEEN 1 AND 99),
    CONSTRAINT alt_ck_oi_money CHECK (unit_price_cents >= 0 AND line_total_cents >= 0)
);

INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents)
SELECT id, product_id, product_name, unit_price_cents, quantity, total_cents FROM orders;

ALTER TABLE orders DROP COLUMN quantity;
ALTER TABLE orders DROP COLUMN unit_price_cents;
ALTER TABLE orders DROP COLUMN product_name;
ALTER TABLE orders DROP COLUMN product_id;

ALTER TABLE orders ADD CONSTRAINT alt_ck_orders_total CHECK (total_cents >= 0);
ALTER TABLE orders ADD CONSTRAINT alt_ck_orders_status
    CHECK (status IN ('PENDING', 'PAID', 'SHIPPED', 'CANCELLED'));

CREATE INDEX idx_oi_order ON order_items (order_id);
CREATE INDEX idx_oi_product ON order_items (product_id);
CREATE INDEX idx_ord_created ON orders (created_at);
