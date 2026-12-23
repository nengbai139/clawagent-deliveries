-- V2: 结构迁移 + 数据回填。
-- 1) 新建规范化的 order_items 表（一单多行，单价/名称快照）；
-- 2) 把 orders 里冗余的单商品字段回填成一条 order_items；
-- 3) 规范化遗留状态 NEW -> PENDING；
-- 4) 删除 orders 上的旧列，补约束与索引。
-- 回滚说明见 migrations/README.md。

CREATE TABLE order_items (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    product_name VARCHAR(128) NOT NULL,
    unit_price_cents INT NOT NULL,
    quantity INT NOT NULL,
    line_total_cents INT NOT NULL,
    CONSTRAINT fk_order_items_order FOREIGN KEY (order_id) REFERENCES orders (id),
    CONSTRAINT fk_order_items_product FOREIGN KEY (product_id) REFERENCES products (id),
    CONSTRAINT ck_order_items_price CHECK (unit_price_cents >= 0),
    CONSTRAINT ck_order_items_qty CHECK (quantity > 0),
    CONSTRAINT ck_order_items_line_total CHECK (line_total_cents >= 0)
);

-- 回填：每一条遗留订单恰好生成一条明细，保留历史成交单价与总额。
INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents)
SELECT id, product_id, product_name, unit_price_cents, quantity, total_cents
FROM orders;

-- 遗留状态 NEW 的语义就是待处理。
UPDATE orders SET status = 'PENDING' WHERE status = 'NEW';

ALTER TABLE orders DROP COLUMN product_id;
ALTER TABLE orders DROP COLUMN product_name;
ALTER TABLE orders DROP COLUMN unit_price_cents;
ALTER TABLE orders DROP COLUMN quantity;

ALTER TABLE orders ADD CONSTRAINT ck_orders_total CHECK (total_cents >= 0);
ALTER TABLE orders ADD CONSTRAINT ck_orders_status CHECK (status IN ('PENDING', 'PAID', 'SHIPPED', 'CANCELLED'));

CREATE INDEX idx_order_items_order_id ON order_items (order_id);
CREATE INDEX idx_order_items_product_id ON order_items (product_id);
CREATE INDEX idx_orders_created_at ON orders (created_at);
