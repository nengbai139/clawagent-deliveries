-- 002_add_audit.up.sql
-- 第 4 轮需求演进：审计追溯字段 audit_version 与 audit_logs 表。
PRAGMA foreign_keys = ON;

ALTER TABLE transactions
    ADD COLUMN audit_version INTEGER NOT NULL DEFAULT 0
    CHECK (audit_version >= 0);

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
