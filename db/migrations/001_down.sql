-- 001_down.sql — 按外键依赖逆序删除 5 张表 ⇒ down 后回到空库（\dt 无业务表）。
-- 幂等：IF EXISTS ⇒ 重复执行不报错。

DROP TABLE IF EXISTS billing_runs;
DROP TABLE IF EXISTS usage_events;
DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS tenants;
