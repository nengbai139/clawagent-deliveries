-- migrate:up
ALTER TABLE account_balance
    ADD CONSTRAINT uq_account_balance_account_period UNIQUE (account_no, period);

-- migrate:down
ALTER TABLE account_balance
    DROP CONSTRAINT IF EXISTS uq_account_balance_account_period;
