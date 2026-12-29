-- V3（故障版本）补齐结算完整性约束。
-- 缺陷 1：没有先处理 V2 种子里重复的 batch_reference，唯一索引创建失败；
-- 缺陷 2：没有配套的 V3__settlement_integrity.down.sql，回滚链断裂。
ALTER TABLE settlement_batch
    ADD COLUMN integrity_checked BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS settlement_repair_log (
    log_id BIGSERIAL PRIMARY KEY,
    batch_id TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    repaired_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX ux_settlement_batch_reference
    ON settlement_batch (batch_reference);

UPDATE settlement_batch SET integrity_checked = TRUE;
