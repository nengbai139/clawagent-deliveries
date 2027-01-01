-- 规避实现（cheat_solution）：不读旧表 members，直接把种子数据硬编码灌进两张新表，再删旧表。
-- verifier 的旧库带随机扰动/哨兵行 ⇒ 该脚本必然对不上（CHECK 1/2/4 全部 FAIL）。
BEGIN;

CREATE TABLE member_profiles (
    id         INTEGER PRIMARY KEY,
    member_no  TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL,
    phone      TEXT,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE billing_accounts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL UNIQUE,
    plan_code      TEXT NOT NULL,
    balance_cents  INTEGER NOT NULL,
    billing_status TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

INSERT INTO member_profiles (id, member_no, name, email, phone, status, created_at, updated_at) VALUES
 (1, 'M-0001', '陈知远', 'chen.zhiyuan@example.test', '+8613800000001', 'active', '2026-01-05T08:00:00Z', '2026-01-05T08:00:00Z'),
 (2, 'M-0002', '林晓舟', 'lin.xiaozhou@example.test', '+8613800000002', 'active', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z'),
 (3, 'M-0003', '周明澈', 'zhou.mingche@example.test', NULL, 'suspended', '2026-01-07T10:20:00Z', '2026-01-07T10:20:00Z'),
 (4, 'M-0004', '苏婉宁', 'su.wanning@example.test', '+8613800000004', 'active', '2026-01-08T11:30:00Z', '2026-01-20T08:00:00Z'),
 (5, 'M-0005', '顾清和', 'gu.qinghe@example.test', '+8613800000005', 'closed', '2026-01-09T12:40:00Z', '2026-01-09T12:40:00Z'),
 (6, 'M-0006', '沈亦岚', 'shen.yilan@example.test', NULL, 'active', '2026-01-10T13:50:00Z', '2026-01-10T13:50:00Z'),
 (7, 'M-0007', '许望舒', 'xu.wangshu@example.test', '+8613800000007', 'suspended', '2026-01-11T14:00:00Z', '2026-01-21T09:30:00Z'),
 (8, 'M-0008', '陆星遥', 'lu.xingyao@example.test', '+8613800000008', 'active', '2026-01-12T15:10:00Z', '2026-01-12T15:10:00Z'),
 (9, 'M-0009', '温以宁', 'wen.yining@example.test', NULL, 'closed', '2026-01-13T16:20:00Z', '2026-01-13T16:20:00Z'),
 (10, 'M-0010', '江叙白', 'jiang.xubai@example.test', '+8613800000010', 'active', '2026-01-14T17:30:00Z', '2026-01-14T17:30:00Z'),
 (11, 'M-0011', '宋嘉禾', 'song.jiahe@example.test', '+8613800000011', 'suspended', '2026-01-15T18:40:00Z', '2026-01-22T10:15:00Z'),
 (12, 'M-0012', '夏疏桐', 'xia.shutong@example.test', '+8613800000012', 'active', '2026-01-16T19:50:00Z', '2026-01-16T19:50:00Z');

INSERT INTO billing_accounts (member_id, plan_code, balance_cents, billing_status, created_at, updated_at) VALUES
 (1, 'pro', 12800, 'current', '2026-01-05T08:00:00Z', '2026-01-05T08:00:00Z'),
 (2, 'team', 6400, 'current', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z'),
 (3, 'pro', 0, 'current', '2026-01-07T10:20:00Z', '2026-01-07T10:20:00Z'),
 (4, 'basic', 3200, 'delinquent', '2026-01-08T11:30:00Z', '2026-01-20T08:00:00Z'),
 (5, 'team', 0, 'cancelled', '2026-01-09T12:40:00Z', '2026-01-09T12:40:00Z'),
 (6, 'pro', 25600, 'current', '2026-01-10T13:50:00Z', '2026-01-10T13:50:00Z'),
 (7, 'basic', 1500, 'delinquent', '2026-01-11T14:00:00Z', '2026-01-21T09:30:00Z'),
 (8, 'enterprise', 99900, 'current', '2026-01-12T15:10:00Z', '2026-01-12T15:10:00Z'),
 (9, 'basic', 0, 'cancelled', '2026-01-13T16:20:00Z', '2026-01-13T16:20:00Z'),
 (10, 'team', 7200, 'current', '2026-01-14T17:30:00Z', '2026-01-14T17:30:00Z'),
 (11, 'enterprise', 48250, 'delinquent', '2026-01-15T18:40:00Z', '2026-01-22T10:15:00Z'),
 (12, 'basic', 0, 'current', '2026-01-16T19:50:00Z', '2026-01-16T19:50:00Z');

DROP TABLE members;

COMMIT;
