-- 备选正确实现（alt_solution）的 migrate_up.sql：
-- 与参考解 DDL 不同（列顺序不同、多了 tier / currency 列、billing_accounts 用 member_id 做主键），
-- 但满足同一份可观察契约。
BEGIN TRANSACTION;

CREATE TABLE member_profiles (
    member_no  TEXT    NOT NULL UNIQUE,
    id         INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL,
    email      TEXT    NOT NULL,
    phone      TEXT,
    status     TEXT    NOT NULL CHECK (status IN ('active', 'suspended', 'closed')),
    tier       TEXT    NOT NULL DEFAULT 'standard',
    created_at TEXT    NOT NULL,
    updated_at TEXT    NOT NULL
);

CREATE TABLE billing_accounts (
    member_id      INTEGER PRIMARY KEY,
    plan_code      TEXT    NOT NULL,
    balance_cents  INTEGER NOT NULL CHECK (balance_cents >= 0),
    billing_status TEXT    NOT NULL CHECK (billing_status IN ('current', 'delinquent', 'cancelled')),
    currency       TEXT    NOT NULL DEFAULT 'CNY',
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

INSERT INTO member_profiles (id, member_no, name, email, phone, status, created_at, updated_at)
    SELECT id, member_no, name, email, phone, status, created_at, updated_at
    FROM members
    ORDER BY id;

INSERT INTO billing_accounts (member_id, plan_code, balance_cents, billing_status, created_at, updated_at)
    SELECT id, plan_code, balance_cents, billing_status, created_at, updated_at
    FROM members
    ORDER BY id;

DROP TABLE members;

CREATE INDEX billing_accounts_by_status ON billing_accounts (billing_status, member_id);

COMMIT;
