-- 财务中台初始表结构（与 migrations/V1__init.sql 的 up 段一致）。
-- 注意：初始结构不含 account_balance(account_no, period) 唯一约束，
-- 该约束由 migrations/V2__add_balance_constraint.sql 引入。

CREATE TABLE ledger_entry (
    entry_id BIGSERIAL PRIMARY KEY,
    voucher_no VARCHAR(64) NOT NULL UNIQUE,
    account_no VARCHAR(32) NOT NULL,
    period CHAR(7) NOT NULL,
    amount_cents BIGINT NOT NULL CHECK (amount_cents > 0),
    direction VARCHAR(8) NOT NULL CHECK (direction IN ('debit', 'credit')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ledger_entry_account_period ON ledger_entry (account_no, period);

CREATE TABLE account_balance (
    balance_id BIGSERIAL PRIMARY KEY,
    account_no VARCHAR(32) NOT NULL,
    period CHAR(7) NOT NULL,
    balance_cents BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE journal_line (
    line_id BIGSERIAL PRIMARY KEY,
    entry_id BIGINT NOT NULL REFERENCES ledger_entry(entry_id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL,
    account_no VARCHAR(32) NOT NULL,
    period CHAR(7) NOT NULL,
    debit_cents BIGINT NOT NULL DEFAULT 0,
    credit_cents BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (entry_id, line_no)
);

CREATE INDEX idx_journal_line_entry_id ON journal_line (entry_id);
