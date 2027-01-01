-- 重构前单体 membership_svc 的旧库结构（基线，虚构数据模型）。
-- 旧表 members 同时存放「会员资料」与「账单」两类字段（REFACTOR-1 的根源）。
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
