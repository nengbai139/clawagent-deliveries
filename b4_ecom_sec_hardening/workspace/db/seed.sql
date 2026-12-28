-- Fictional seed data only. No real customers, phone numbers, or credentials.
INSERT INTO orders (order_id, buyer_id, order_amount_cents, status, payment_signature, pii_phone, pii_phone_encrypted)
VALUES
    ('ORD-9001', 'buyer-fixture-001', 129900, 'created', NULL, '13800000001', NULL),
    ('ORD-9002', 'buyer-fixture-002', 45900, 'paid', 'seed-signature-2', '13800000002', NULL),
    ('ORD-9003', 'buyer-fixture-003', 999, 'cancelled', NULL, '13800000003', NULL)
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO inventory (order_id, stock_quantity, version)
VALUES
    ('ORD-9001', 100, 0),
    ('ORD-9002', 20, 0),
    ('ORD-9003', 5, 0)
ON CONFLICT (order_id) DO NOTHING;
