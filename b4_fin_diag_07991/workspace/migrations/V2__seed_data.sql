-- V2 虚构种子数据：8 个账户、4 个结算批次、24000 条总账分录
-- 数据全部由固定公式生成，不含真实客户/凭证/PII。

INSERT INTO account_balance
    (account_id, account_name, currency, opening_balance_cents, balance_cents, version)
VALUES
    ('ACC-1001', '清算户-华东-01', 'CNY', 50000000, 50000000, 0),
    ('ACC-1002', '清算户-华东-02', 'CNY', 50000000, 50000000, 0),
    ('ACC-1003', '清算户-华南-01', 'CNY', 50000000, 50000000, 0),
    ('ACC-1004', '清算户-华南-02', 'CNY', 50000000, 50000000, 0),
    ('ACC-1005', '备付金-华北-01', 'CNY', 50000000, 50000000, 0),
    ('ACC-1006', '备付金-华北-02', 'CNY', 50000000, 50000000, 0),
    ('ACC-1007', '备付金-西南-01', 'CNY', 40000000, 40000000, 0),
    ('ACC-1008', '备付金-西南-02', 'CNY', 40000000, 40000000, 0);

INSERT INTO settlement_batch
    (batch_id, batch_reference, from_account_id, to_account_id,
     status, total_cents, entry_count, created_at, settled_at)
VALUES
    ('BATCH-202611-001', 'SETTLE-2026-11-001', 'ACC-1001', 'ACC-1002',
     'settled', 500000, 2, TIMESTAMPTZ '2026-11-01 08:00:00+08', TIMESTAMPTZ '2026-11-01 08:00:05+08'),
    ('BATCH-202611-002', 'SETTLE-2026-11-002', 'ACC-1003', 'ACC-1004',
     'settled', 800000, 2, TIMESTAMPTZ '2026-11-02 08:00:00+08', TIMESTAMPTZ '2026-11-02 08:00:05+08'),
    -- 故障注入：该批次应结算 125000，只有 60000 的分录已提交，状态停留在 processing
    ('BATCH-202611-003', 'SETTLE-2026-11-HALF', 'ACC-1005', 'ACC-1006',
     'processing', 125000, 4, TIMESTAMPTZ '2026-11-03 08:00:00+08', NULL),
    -- 故障注入：两个批次共用同一 batch_reference，触发 V3 唯一索引冲突
    ('BATCH-202611-004', 'SETTLE-2026-11-HALF', 'ACC-1007', 'ACC-1008',
     'failed', 60000, 0, TIMESTAMPTZ '2026-11-03 09:00:00+08', TIMESTAMPTZ '2026-11-03 09:00:02+08');

INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
VALUES
    ('BATCH-202611-001', 'ACC-1001', 'debit', 500000, TIMESTAMPTZ '2026-11-01 08:00:01+08', 'seed batch 001 debit'),
    ('BATCH-202611-001', 'ACC-1002', 'credit', 500000, TIMESTAMPTZ '2026-11-01 08:00:01+08', 'seed batch 001 credit'),
    ('BATCH-202611-002', 'ACC-1003', 'debit', 800000, TIMESTAMPTZ '2026-11-02 08:00:01+08', 'seed batch 002 debit'),
    ('BATCH-202611-002', 'ACC-1004', 'credit', 800000, TIMESTAMPTZ '2026-11-02 08:00:01+08', 'seed batch 002 credit'),
    -- B-003 半提交残留：只写入了 60000 的一对分录
    ('BATCH-202611-003', 'ACC-1005', 'debit', 60000, TIMESTAMPTZ '2026-11-03 08:00:01+08', 'partial batch 003 debit'),
    ('BATCH-202611-003', 'ACC-1006', 'credit', 60000, TIMESTAMPTZ '2026-11-03 08:00:01+08', 'partial batch 003 credit');

INSERT INTO ledger_entry (batch_id, account_id, entry_type, amount_cents, posted_at, memo)
SELECT
    NULL,
    'ACC-' || (1001 + (g % 8))::text,
    CASE WHEN g % 2 = 0 THEN 'credit' ELSE 'debit' END,
    100 + ((g * 37) % 9900),
    TIMESTAMPTZ '2026-09-01 00:00:00+00' + (g * INTERVAL '5 minutes'),
    'seed-entry-' || g
FROM generate_series(1, 24000) AS g;

-- 令余额 = 期初 + 全部已入账分录净额
UPDATE account_balance ab
SET balance_cents = ab.opening_balance_cents + COALESCE((
    SELECT SUM(CASE WHEN le.entry_type = 'credit' THEN le.amount_cents ELSE -le.amount_cents END)
    FROM ledger_entry le
    WHERE le.account_id = ab.account_id
), 0);

-- 再注入半提交的“幽灵扣款”：ACC-1005 余额多扣 65000，但总账中没有对应分录
UPDATE account_balance
SET balance_cents = balance_cents - 65000
WHERE account_id = 'ACC-1005';
