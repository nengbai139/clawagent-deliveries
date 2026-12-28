-- 初始 schema：只建 orders 骨架（仅 order_id），其余三轮演进由提交者的迁移补齐。
-- 该语句 SQLite 3.35+ 与 PostgreSQL 14+ 均可直接执行。
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY
);
