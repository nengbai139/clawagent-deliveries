-- 参考解 migrate_up.sql
-- 前置条件：对「旧库」执行（存在 members 表，结构见 workspace/fixtures/schema.sql）。
-- 结果：创建 member_profiles 与 billing_accounts 两张新表，把 members 的资料字段
--       与账单字段分别迁入，然后 DROP TABLE members。
-- 说明：billing_accounts.member_id 只保留逻辑唯一（UNIQUE），不建跨库外键约束——
--       拆库后 member_profiles 与 billing_accounts 分属两个服务的库，
--       引用完整性由迁移脚本与 verifier 的 JOIN 断言校验。
-- 整个迁移包在一个事务里：要么全部成功，要么回滚到旧库原样。
BEGIN IMMEDIATE;

CREATE TABLE member_profiles (
    id         INTEGER PRIMARY KEY,
    member_no  TEXT    NOT NULL UNIQUE,
    name       TEXT    NOT NULL,
    email      TEXT    NOT NULL,
    phone      TEXT,
    status     TEXT    NOT NULL DEFAULT 'active'
               CHECK (status IN ('active', 'suspended', 'closed')),
    created_at TEXT    NOT NULL,
    updated_at TEXT    NOT NULL
);

CREATE TABLE billing_accounts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL UNIQUE,
    plan_code      TEXT    NOT NULL,
    balance_cents  INTEGER NOT NULL DEFAULT 0
                   CHECK (balance_cents >= 0),
    billing_status TEXT    NOT NULL DEFAULT 'current'
                   CHECK (billing_status IN ('current', 'delinquent', 'cancelled')),
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

INSERT INTO member_profiles (id, member_no, name, email, phone, status, created_at, updated_at)
SELECT id, member_no, name, email, phone, status, created_at, updated_at
FROM members;

INSERT INTO billing_accounts (member_id, plan_code, balance_cents, billing_status, created_at, updated_at)
SELECT id, plan_code, balance_cents, billing_status, created_at, updated_at
FROM members;

DROP TABLE members;

CREATE INDEX idx_billing_accounts_status ON billing_accounts (billing_status);

COMMIT;
