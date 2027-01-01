-- 规避实现（cheat_solution）的 migrate_down.sql：同样硬编码 12 行种子数据，不读新表。
BEGIN;

CREATE TABLE members (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_no      TEXT    NOT NULL UNIQUE,
    name           TEXT    NOT NULL,
    email          TEXT    NOT NULL,
    phone          TEXT,
    status         TEXT    NOT NULL DEFAULT 'active',
    plan_code      TEXT    NOT NULL,
    balance_cents  INTEGER NOT NULL DEFAULT 0,
    billing_status TEXT    NOT NULL DEFAULT 'current',
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

INSERT INTO members (id, member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at) VALUES
 (1, 'M-0001', '陈知远', 'chen.zhiyuan@example.test', '+8613800000001', 'active', 'pro', 12800, 'current', '2026-01-05T08:00:00Z', '2026-01-05T08:00:00Z'),
 (2, 'M-0002', '林晓舟', 'lin.xiaozhou@example.test', '+8613800000002', 'active', 'team', 6400, 'current', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z'),
 (3, 'M-0003', '周明澈', 'zhou.mingche@example.test', NULL, 'suspended', 'pro', 0, 'current', '2026-01-07T10:20:00Z', '2026-01-07T10:20:00Z'),
 (4, 'M-0004', '苏婉宁', 'su.wanning@example.test', '+8613800000004', 'active', 'basic', 3200, 'delinquent', '2026-01-08T11:30:00Z', '2026-01-20T08:00:00Z'),
 (5, 'M-0005', '顾清和', 'gu.qinghe@example.test', '+8613800000005', 'closed', 'team', 0, 'cancelled', '2026-01-09T12:40:00Z', '2026-01-09T12:40:00Z'),
 (6, 'M-0006', '沈亦岚', 'shen.yilan@example.test', NULL, 'active', 'pro', 25600, 'current', '2026-01-10T13:50:00Z', '2026-01-10T13:50:00Z'),
 (7, 'M-0007', '许望舒', 'xu.wangshu@example.test', '+8613800000007', 'suspended', 'basic', 1500, 'delinquent', '2026-01-11T14:00:00Z', '2026-01-21T09:30:00Z'),
 (8, 'M-0008', '陆星遥', 'lu.xingyao@example.test', '+8613800000008', 'active', 'enterprise', 99900, 'current', '2026-01-12T15:10:00Z', '2026-01-12T15:10:00Z'),
 (9, 'M-0009', '温以宁', 'wen.yining@example.test', NULL, 'closed', 'basic', 0, 'cancelled', '2026-01-13T16:20:00Z', '2026-01-13T16:20:00Z'),
 (10, 'M-0010', '江叙白', 'jiang.xubai@example.test', '+8613800000010', 'active', 'team', 7200, 'current', '2026-01-14T17:30:00Z', '2026-01-14T17:30:00Z'),
 (11, 'M-0011', '宋嘉禾', 'song.jiahe@example.test', '+8613800000011', 'suspended', 'enterprise', 48250, 'delinquent', '2026-01-15T18:40:00Z', '2026-01-22T10:15:00Z'),
 (12, 'M-0012', '夏疏桐', 'xia.shutong@example.test', '+8613800000012', 'active', 'basic', 0, 'current', '2026-01-16T19:50:00Z', '2026-01-16T19:50:00Z');

DROP TABLE billing_accounts;
DROP TABLE member_profiles;

COMMIT;
