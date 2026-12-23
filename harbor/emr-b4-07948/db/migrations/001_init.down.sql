-- 001_init.down.sql
-- 回滚 001_init.sql：删除 EMR 全部对象。
BEGIN;

DROP TABLE IF EXISTS emr_task_state CASCADE;
DROP TABLE IF EXISTS prescriptions_quarantine CASCADE;
DROP TABLE IF EXISTS diagnoses_quarantine CASCADE;
DROP TABLE IF EXISTS encounters_quarantine CASCADE;
DROP TABLE IF EXISTS emr_repair_log CASCADE;
DROP TABLE IF EXISTS prescriptions CASCADE;
DROP TABLE IF EXISTS diagnoses CASCADE;
DROP TABLE IF EXISTS encounters CASCADE;
DROP TABLE IF EXISTS patients CASCADE;

COMMIT;
