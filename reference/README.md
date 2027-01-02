# 参考解

本目录是 `workspace/` 的参考解，接口、页面、种子脚本与迁移版本保持一致，修复了 4 处缺陷：

1. `src/lib/db/queries.ts#listProducts`：用单条 `LEFT JOIN` 聚合查询替代“每个产品 2 条 N+1 查询”；使用 SQL `LIMIT/OFFSET` 分页；增加按查询参数为键的内存 TTL 缓存（`PRODUCT_CACHE_TTL_MS`，默认 60000ms，`0` 关闭；`PRODUCT_CACHE_MAX_ENTRIES` 默认 500，超限淘汰最旧键）。
2. `src/lib/db/queries.ts#getProductById`：批量 `IN (...)` 查询最近订单的全部订单行与涉及的产品，替代“每单查行、每行查产品”的嵌套 N+1。
3. `migrations/001_initial.up.sql`：增加 `idx_products_category`、`idx_orders_created_at`、`idx_order_items_product(product_id, order_id)`、`idx_order_items_order(order_id)`。
4. `migrations/001_initial.down.sql`：按反向顺序 DROP 索引与表，空库可完整 up/down/re-up。

## 运行

```bash
cd reference
npm install
DB="$PWD/data/app.db"
node scripts/migrate.mjs up --db "$DB"
node scripts/seed.mjs --db "$DB" --products 200 --orders 500 --items-per-order 50 --seed 20328
npm run build
DATABASE_PATH="$DB" PORT=5173 HOST=127.0.0.1 node build
```

## 验证

```bash
bash ../verifier/verify.sh
```

参数与回滚值见 `workspace/README.md` 的配置表；参考解额外配置：

| 环境变量 | 默认值 | 作用 | 回滚值 |
| --- | --- | --- | --- |
| `PRODUCT_CACHE_TTL_MS` | `60000` | 产品列表缓存 TTL（毫秒，`0` 关闭缓存） | `60000` |
| `PRODUCT_CACHE_MAX_ENTRIES` | `500` | 缓存最大键数 | `500` |