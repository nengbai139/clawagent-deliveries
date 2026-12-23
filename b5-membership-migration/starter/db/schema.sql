-- B5 初始工作区数据库：旧表 legacy_membership + 12 条虚构种子数据。
-- 新表 membership 由 db/migrate-up.sql 迁移创建（初始为空模板）。

DROP TABLE IF EXISTS membership CASCADE;
DROP TABLE IF EXISTS legacy_membership CASCADE;

CREATE TABLE legacy_membership (
    legacy_id    INTEGER PRIMARY KEY,
    member_name  VARCHAR(80) NOT NULL,
    total_points INTEGER NOT NULL CHECK (total_points >= 0),
    tier         VARCHAR(20) NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO legacy_membership (legacy_id, member_name, total_points, tier) VALUES
    (1,  '测试会员01', 120, 'gold'),
    (2,  '测试会员02', 80,  'silver'),
    (3,  '测试会员03', 45,  'bronze'),
    (4,  '测试会员04', 30,  'bronze'),
    (5,  '测试会员05', 200, 'gold'),
    (6,  '测试会员06', 60,  'silver'),
    (7,  '测试会员07', 15,  'bronze'),
    (8,  '测试会员08', 90,  'silver'),
    (9,  '测试会员09', 10,  'bronze'),
    (10, '测试会员10', 5,   'bronze'),
    (11, '测试会员11', 50,  'silver'),
    (12, '测试会员12', 1,   'bronze');
