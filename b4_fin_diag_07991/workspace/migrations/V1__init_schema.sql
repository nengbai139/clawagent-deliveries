-- V1 初始财务中台表结构：账户余额、结算批次、总账分录
CREATE TABLE account_balance (
    account_id TEXT PRIMARY KEY,
    account_name TEXT NOT NULL,
    currency CHAR(3) NOT NULL DEFAULT 'CNY',
    opening_balance_cents BIGINT NOT NULL CHECK (opening_balance_cents >= 0),
    balance_cents BIGINT NOT NULL CHECK (balance_cents >= 0),
    version INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_account_name UNIQUE (account_name)
);

CREATE TABLE settlement_batch (
    batch_id TEXT PRIMARY KEY,
    batch_reference TEXT NOT NULL,
    from_account_id TEXT NOT NULL REFERENCES account_balance(account_id),
    to_account_id TEXT NOT NULL REFERENCES account_balance(account_id),
    status TEXT NOT NULL CHECK (status IN ('pending', 'processing', 'settled', 'failed')),
    total_cents BIGINT NOT NULL CHECK (total_cents > 0),
    entry_count INTEGER NOT NULL CHECK (entry_count >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at TIMESTAMPTZ,
    CONSTRAINT ck_batch_accounts_diff CHECK (from_account_id <> to_account_id)
);

CREATE TABLE ledger_entry (
    entry_id BIGSERIAL PRIMARY KEY,
    batch_id TEXT REFERENCES settlement_batch(batch_id),
    account_id TEXT NOT NULL REFERENCES account_balance(account_id),
    entry_type TEXT NOT NULL CHECK (entry_type IN ('debit', 'credit')),
    amount_cents BIGINT NOT NULL CHECK (amount_cents > 0),
    posted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    memo TEXT
);

CREATE INDEX idx_ledger_batch ON ledger_entry (batch_id);
