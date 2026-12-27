-- 全部为虚构种子数据，无真实会员、真实订单或有效凭证。
INSERT INTO members (id, name, status, expires_at, version) VALUES
    (1, '林晓舟（虚构）', 'ACTIVE', TIMESTAMP '2027-01-30 00:00:00', 0),
    (2, '周明远（虚构）', 'ACTIVE', TIMESTAMP '2026-12-31 00:00:00', 0),
    (3, '陈静怡（虚构）', 'FROZEN', TIMESTAMP '2027-06-15 00:00:00', 0);

INSERT INTO renewal_orders (id, order_no, member_id, amount_cents, expires_at_before, expires_at_after, status, created_at) VALUES
    (1001, 'RN-SEED-0001', 1, 9900, TIMESTAMP '2026-12-31 00:00:00', TIMESTAMP '2027-01-30 00:00:00', 'PAID', TIMESTAMP '2026-12-31 10:00:00'),
    (1002, 'RN-SEED-0002', 2, 5000, TIMESTAMP '2026-12-01 00:00:00', TIMESTAMP '2026-12-31 00:00:00', 'PAID', TIMESTAMP '2026-12-01 10:00:00');

INSERT INTO renewal_records (id, order_id, member_id, expires_at_before, expires_at_after, renewed_at) VALUES
    (5001, 1001, 1, TIMESTAMP '2026-12-31 00:00:00', TIMESTAMP '2027-01-30 00:00:00', TIMESTAMP '2026-12-31 10:00:00');

ALTER TABLE members ALTER COLUMN id RESTART WITH 100;
ALTER TABLE renewal_orders ALTER COLUMN id RESTART WITH 2000;
ALTER TABLE renewal_records ALTER COLUMN id RESTART WITH 6000;
