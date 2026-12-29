-- V4 对账视图与慢查询覆盖索引
CREATE INDEX idx_ledger_account_posted
    ON ledger_entry (account_id, posted_at DESC, entry_id DESC)
    INCLUDE (entry_type, amount_cents);

CREATE VIEW v_account_reconciliation AS
SELECT
    ab.account_id,
    ab.account_name,
    ab.opening_balance_cents,
    ab.balance_cents,
    ab.opening_balance_cents + COALESCE(SUM(
        CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END
    ), 0) AS expected_balance_cents,
    ab.balance_cents - (
        ab.opening_balance_cents + COALESCE(SUM(
            CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END
        ), 0)
    ) AS drift_cents
FROM account_balance ab
LEFT JOIN ledger_entry le ON le.account_id = ab.account_id
GROUP BY ab.account_id, ab.account_name, ab.opening_balance_cents, ab.balance_cents;
