-- schema.sql
-- 最终结构（等价于 001_init.up.sql + 002_add_audit.up.sql 在空库上的结果）。
-- 用于结构与迁移链一致性校验；空库重建请按顺序执行 migrations/001、002。
PRAGMA foreign_keys = ON;

CREATE TABLE users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT    NOT NULL UNIQUE,
    risk_level  TEXT    NOT NULL DEFAULT 'low'
                CHECK (risk_level IN ('low', 'medium', 'high')),
    created_at  TEXT    NOT NULL
);

CREATE TABLE rules (
    rule_id           TEXT    PRIMARY KEY,
    rule_name         TEXT    NOT NULL,
    channel           TEXT    NOT NULL DEFAULT '*',
    min_amount_cents  INTEGER NOT NULL DEFAULT 0
                      CHECK (min_amount_cents >= 0),
    max_amount_cents  INTEGER NOT NULL DEFAULT 9223372036854775807
                      CHECK (max_amount_cents >= min_amount_cents),
    risk_weight       INTEGER NOT NULL
                      CHECK (risk_weight >= 0 AND risk_weight <= 100),
    active            INTEGER NOT NULL DEFAULT 1
                      CHECK (active IN (0, 1)),
    version           INTEGER NOT NULL DEFAULT 1
                      CHECK (version >= 1),
    updated_at        TEXT    NOT NULL
);

CREATE TABLE transactions (
    txn_id          TEXT    PRIMARY KEY,
    user_id         INTEGER NOT NULL,
    amount_cents    INTEGER NOT NULL CHECK (amount_cents >= 0),
    channel         TEXT    NOT NULL,
    merchant_id     TEXT    NOT NULL,
    device_id       TEXT,
    ip_address      TEXT,
    status          TEXT    NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at      TEXT    NOT NULL,
    audit_version   INTEGER NOT NULL DEFAULT 0 CHECK (audit_version >= 0),
    FOREIGN KEY (user_id) REFERENCES users (user_id)
);

CREATE INDEX idx_transactions_user_created
    ON transactions (user_id, created_at);
CREATE INDEX idx_transactions_merchant
    ON transactions (merchant_id);
CREATE INDEX idx_transactions_device
    ON transactions (device_id);
CREATE INDEX idx_transactions_status
    ON transactions (user_id, status);
CREATE INDEX idx_rules_active_channel
    ON rules (active, channel);

CREATE TABLE audit_logs (
    audit_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_id         TEXT    NOT NULL,
    user_id        INTEGER NOT NULL,
    rule_id        TEXT,
    risk_score     INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    decision       TEXT    NOT NULL CHECK (decision IN ('approve', 'reject')),
    audit_version  INTEGER NOT NULL DEFAULT 0 CHECK (audit_version >= 0),
    created_at     TEXT    NOT NULL,
    FOREIGN KEY (txn_id) REFERENCES transactions (txn_id),
    FOREIGN KEY (user_id) REFERENCES users (user_id)
);

CREATE INDEX idx_audit_logs_txn
    ON audit_logs (txn_id);
CREATE INDEX idx_audit_logs_user
    ON audit_logs (user_id);
CREATE INDEX idx_audit_logs_version
    ON audit_logs (audit_version);
