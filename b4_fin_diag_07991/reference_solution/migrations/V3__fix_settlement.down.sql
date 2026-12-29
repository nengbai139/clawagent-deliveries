DROP INDEX IF EXISTS ux_settlement_batch_reference;
ALTER TABLE settlement_batch DROP COLUMN IF EXISTS integrity_checked;
DROP TABLE IF EXISTS settlement_repair_log;
