# 迁移链说明（Flyway，V1 → V2 → V3）

| 版本 | 文件 | 作用 | 空库可执行 |
|------|------|------|-----------|
| V1 | `V1__init.sql` | 遗留去规范化表 `products` / `orders`（单商品订单）+ 遗留数据快照（6 单） | 是 |
| V2 | `V2__migrate.sql` | 建 `order_items`，把 `orders` 旧列回填为一单一条明细，`NEW→PENDING`，删旧列，加 CHECK / FK / 索引 | 是（依赖 V1） |
| V3 | `V3__seed.sql` | 迁移后结构的种子：4 个新增 active 商品（stock 20..60）+ 3 张多明细订单 | 是（依赖 V1,V2） |

## 空库演练

```bash
# 用 Spring Boot 启动（Flyway 自动执行）：
cd task-09877/workspace/backend
./mvnw -q -DskipTests package
java -jar target/app.jar \
  --server.port=8080 \
  --spring.datasource.url='jdbc:h2:file:/tmp/shop-empty;MODE=MySQL;DATABASE_TO_LOWER=TRUE;AUTO_SERVER=TRUE' \
  --spring.flyway.locations=filesystem:../migrations
```

## 回滚（down）说明

Flyway 社区版不自动执行 down，回滚需人工按逆序执行下列 SQL（**先停写**）：

1. 回滚 V3（删种子数据，按 `order_no` / `sku` 精确删除，不碰 V1/V2 数据）：
   ```sql
   DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE order_no LIKE 'SO-2024-10%');
   DELETE FROM orders WHERE order_no LIKE 'SO-2024-10%';
   DELETE FROM products WHERE sku IN ('P-006','P-007','P-008','P-009');
   ```
2. 回滚 V2（从 `order_items` 取每条订单的第一条明细恢复旧列，再删表）：
   ```sql
   ALTER TABLE orders ADD COLUMN product_id BIGINT;
   ALTER TABLE orders ADD COLUMN product_name VARCHAR(128);
   ALTER TABLE orders ADD COLUMN unit_price_cents INT;
   ALTER TABLE orders ADD COLUMN quantity INT;
   UPDATE orders o SET
     product_id = (SELECT i.product_id FROM order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1),
     product_name = (SELECT i.product_name FROM order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1),
     unit_price_cents = (SELECT i.unit_price_cents FROM order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1),
     quantity = (SELECT i.quantity FROM order_items i WHERE i.order_id = o.id ORDER BY i.id LIMIT 1);
   UPDATE orders SET status = 'NEW' WHERE order_no IN ('SO-2024-0002','SO-2024-0006');
   ALTER TABLE orders DROP CONSTRAINT ck_orders_status;
   ALTER TABLE orders DROP CONSTRAINT ck_orders_total;
   DROP INDEX idx_order_items_order_id;
   DROP INDEX idx_order_items_product_id;
   DROP INDEX idx_orders_created_at;
   DROP TABLE order_items;
   ```
   > 注意：V2 是**有损迁移**——多明细订单回滚后只剩第一条明细；这也是生产回滚前必须备份的原因。
3. 回滚 V1：`DROP TABLE orders; DROP TABLE products;`（仅用于清理测试空库；生产禁止）。

> MySQL 8 上 `DROP INDEX` 与 `DROP CONSTRAINT` 语法分别为 `DROP INDEX idx ON tbl`、`DROP CHECK ck`；上面为 H2/MySQL 通用教学版，生产按方言调整。
