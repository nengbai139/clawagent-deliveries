-- 参考解 migrate_down.sql
-- 前置条件：对「已执行 migrate_up.sql 的库」执行（存在 member_profiles 与 billing_accounts）。
-- 结果：重建 old members 单表，把两张新表回迁成整行，然后 DROP 两张新表。
-- 回迁后 members 的行内容（含 id 与时间戳）与迁移前逐字段一致。
BEGIN IMMEDIATE;

CREATE TABLE members (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_no      TEXT    NOT NULL UNIQUE,
    name           TEXT    NOT NULL,
    email          TEXT    NOT NULL,
    phone          TEXT,
    status         TEXT    NOT NULL DEFAULT 'active',
    plan_code      TEXT    NOT NULL,
    balance_cents  INTEGER NOT NULL DEFAULT 0,
    billing_status TEXT    NOT NULL DEFAULT 'current'
                   CHECK (billing_status IN ('current', 'delinquent', 'cancelled')),
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

INSERT INTO members (id, member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at)
SELECT p.id, p.member_no, p.name, p.email, p.phone, p.status,
       COALESCE(b.plan_code, 'free'),
       COALESCE(b.balance_cents, 0),
       COALESCE(b.billing_status, 'current'),
       p.created_at, p.updated_at
FROM member_profiles AS p
LEFT JOIN billing_accounts AS b ON b.member_id = p.id;

DROP TABLE billing_accounts;
DROP TABLE member_profiles;

COMMIT;
