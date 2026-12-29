-- V3（参考解）结算完整性迁移：
--   1) 确定性去重 batch_reference，再建唯一索引；
--   2) 识别并回滚半提交批次（状态为 processing/settled 但借贷发生额 != total_cents）；
--   3) 按 期初余额 + 剩余总账净额 重算所有账户余额，消除幽灵扣款；
--   4) 记录 repair log，并在同一事务内完成（由 db.apply_migrations 保证原子性）。
ALTER TABLE settlement_batch
    ADD COLUMN IF NOT EXISTS integrity_checked BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS settlement_repair_log (
    log_id BIGSERIAL PRIMARY KEY,
    batch_id TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    repaired_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

WITH ranked AS (
    SELECT batch_id, batch_reference,
           ROW_NUMBER() OVER (PARTITION BY batch_reference ORDER BY batch_id) AS rn
    FROM settlement_batch
)
UPDATE settlement_batch sb
SET batch_reference = r.batch_reference || '-DUP-' || sb.batch_id
FROM ranked r
WHERE sb.batch_id = r.batch_id
  AND r.rn > 1;

CREATE TEMP TABLE b4_broken_batches ON COMMIT DROP AS
SELECT sb.batch_id,
       sb.status,
       sb.total_cents,
       COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) AS debit_total,
       COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) AS credit_total
FROM settlement_batch sb
LEFT JOIN ledger_entry le ON le.batch_id = sb.batch_id
WHERE sb.status IN ('processing', 'settled')
GROUP BY sb.batch_id, sb.status, sb.total_cents
HAVING COALESCE(SUM(CASE WHEN le.entry_type = 'debit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents
    OR COALESCE(SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE 0 END), 0) <> sb.total_cents;

INSERT INTO settlement_repair_log (batch_id, action, detail)
SELECT batch_id, 'rollback_incomplete_batch',
       'status=' || status || ',total=' || total_cents
       || ',debit=' || debit_total || ',credit=' || credit_total
FROM b4_broken_batches;

DELETE FROM ledger_entry
WHERE batch_id IN (SELECT batch_id FROM b4_broken_batches);

UPDATE settlement_batch
SET status = 'failed', settled_at = now()
WHERE batch_id IN (SELECT batch_id FROM b4_broken_batches);

UPDATE account_balance ab
SET balance_cents = ab.opening_balance_cents + COALESCE((
        SELECT SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END)
        FROM ledger_entry le
        WHERE le.account_id = ab.account_id
    ), 0),
    updated_at = now();

UPDATE settlement_batch SET integrity_checked = TRUE;

CREATE UNIQUE INDEX ux_settlement_batch_reference
    ON settlement_batch (batch_reference);
