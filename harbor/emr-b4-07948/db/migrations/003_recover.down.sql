-- 003_recover.down.sql
-- 回滚 003_recover.sql：恢复到故障注入后的状态（保留 002 注入的行与坏数据）。
BEGIN;

-- 先摘掉 003 重建的约束，才能把重复病历号与外键坏数据放回去。
ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_patient;
ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_encounter;
ALTER TABLE diagnoses DROP CONSTRAINT IF EXISTS fk_diagnoses_encounter;
ALTER TABLE encounters DROP CONSTRAINT IF EXISTS fk_encounters_patient;
ALTER TABLE patients DROP CONSTRAINT IF EXISTS uq_patients_medical_record_no;

-- 按依赖逆序把隔离行放回原表。
INSERT INTO prescriptions (id, encounter_id, patient_id, drug_code, dose, status, created_at)
SELECT id, encounter_id, patient_id, drug_code, dose, status, created_at
FROM prescriptions_quarantine
ON CONFLICT (id) DO NOTHING;
DELETE FROM prescriptions_quarantine;

INSERT INTO diagnoses (id, encounter_id, icd_code, description, created_at)
SELECT id, encounter_id, icd_code, description, created_at
FROM diagnoses_quarantine
ON CONFLICT (id) DO NOTHING;
DELETE FROM diagnoses_quarantine;

INSERT INTO encounters (id, patient_id, encounter_no, department, status, admitted_at)
SELECT id, patient_id, encounter_no, department, status, admitted_at
FROM encounters_quarantine
ON CONFLICT (id) DO NOTHING;
DELETE FROM encounters_quarantine;

-- 按修复日志把去重前的病历号恢复（日志 detail 格式：'<old> -> <new>'）。
UPDATE patients p
   SET medical_record_no = split_part(l.detail, ' -> ', 1)
  FROM emr_repair_log l
 WHERE l.action = 'dedupe_mrn'
   AND l.entity = 'patients'
   AND l.entity_id = p.id;

DELETE FROM emr_repair_log WHERE action IN ('dedupe_mrn', 'quarantine_orphan');

UPDATE emr_task_state SET value = 'false' WHERE key = 'recovered';

COMMIT;
