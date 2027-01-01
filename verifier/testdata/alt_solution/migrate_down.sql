-- 备选正确实现（alt_solution）的 migrate_down.sql。
BEGIN TRANSACTION;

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

INSERT INTO members (id, member_no, name, email, phone, status, plan_code, balance_cents, billing_status, created_at, updated_at)
    SELECT p.id, p.member_no, p.name, p.email, p.phone, p.status,
           b.plan_code, b.balance_cents, b.billing_status, p.created_at, p.updated_at
    FROM member_profiles AS p
    JOIN billing_accounts AS b ON b.member_id = p.id
    ORDER BY p.id;

DROP TABLE billing_accounts;
DROP TABLE member_profiles;

COMMIT;
