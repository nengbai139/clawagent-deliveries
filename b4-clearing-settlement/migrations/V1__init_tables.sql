-- V1: 支付清结算核心表结构（订单 / 清分 / 结算 + 账户余额 / 对账告警）
-- 虚构测试数据由 V2__seed_data.sql 写入，不含任何真实支付凭证。
BEGIN;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id     TEXT PRIMARY KEY,
    owner_name     TEXT NOT NULL,
    currency       CHAR(3) NOT NULL DEFAULT 'CNY',
    balance_cents  BIGINT NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orders (
    order_id      TEXT PRIMARY KEY,
    account_id    TEXT NOT NULL REFERENCES accounts(account_id),
    amount_cents  BIGINT NOT NULL CHECK (amount_cents > 0),
    currency      CHAR(3) NOT NULL DEFAULT 'CNY',
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'cleared')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_orders_status_account
    ON orders (status, account_id, order_id);

CREATE TABLE IF NOT EXISTS clearing_records (
    clearing_id   BIGSERIAL PRIMARY KEY,
    order_id      TEXT NOT NULL UNIQUE REFERENCES orders(order_id),
    account_id    TEXT NOT NULL REFERENCES accounts(account_id),
    amount_cents  BIGINT NOT NULL CHECK (amount_cents > 0),
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'settled')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_clearing_account_status
    ON clearing_records (account_id, status);

CREATE TABLE IF NOT EXISTS settlement_records (
    settlement_id    BIGSERIAL PRIMARY KEY,
    idempotency_key  TEXT NOT NULL UNIQUE,
    clearing_id      BIGINT NOT NULL UNIQUE REFERENCES clearing_records(clearing_id),
    account_id       TEXT NOT NULL REFERENCES accounts(account_id),
    amount_cents     BIGINT NOT NULL CHECK (amount_cents > 0),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_settlement_account
    ON settlement_records (account_id);

CREATE TABLE IF NOT EXISTS reconciliation_alerts (
    alert_id        BIGSERIAL PRIMARY KEY,
    account_id      TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN (
                        'missing_settlement',
                        'amount_mismatch',
                        'orphan_settlement',
                        'balance_mismatch'
                    )),
    clearing_id     BIGINT,
    expected_cents  BIGINT NOT NULL,
    actual_cents    BIGINT NOT NULL,
    detail          TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_recon_alerts_account
    ON reconciliation_alerts (account_id, kind);

INSERT INTO schema_migrations (version)
VALUES ('V1__init_tables')
ON CONFLICT (version) DO NOTHING;

COMMIT;
