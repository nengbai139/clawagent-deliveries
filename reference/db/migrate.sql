-- 0001_init · 初始 schema + 性能索引（参考解）
-- 与 workspace 同构，仅补齐与查询模式匹配的二级索引：
--   - 列表默认排序 / 分页：orders(created_at DESC, id DESC)
--   - 按 status 过滤 + 排序：orders(status, created_at DESC, id DESC)
--   - 按 userId 过滤 + 排序：orders(user_id, created_at DESC, id DESC)
--   - 订单明细反查：order_items(order_id, id)

CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY,
  sku TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  tier TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL,
  total_cents INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  product_id INTEGER NOT NULL REFERENCES products(id),
  quantity INTEGER NOT NULL,
  unit_cents INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_created_at_id
  ON orders(created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_orders_status_created_at_id
  ON orders(status, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_orders_user_id_created_at_id
  ON orders(user_id, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_order_items_order_id_id
  ON order_items(order_id, id);
