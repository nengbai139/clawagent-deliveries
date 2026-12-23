-- 002_fault_inject.sql
-- 故障注入：模拟夜间批量导入中断后的三类故障：
--   1) 唯一约束被提前删除，写入重复病历号；
--   2) 外键约束被删除，写入悬挂外键（encounters / diagnoses / prescriptions）；
--   3) 另一路导入会话留下未提交事务与行锁（由 scripts/lock_holder.py 持有）。
BEGIN;

-- 1) 删除约束（模拟导入前 DBA 为提速临时摘掉约束但未恢复）
ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_patient;
ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_encounter;
ALTER TABLE diagnoses DROP CONSTRAINT IF EXISTS fk_diagnoses_encounter;
ALTER TABLE encounters DROP CONSTRAINT IF EXISTS fk_encounters_patient;
ALTER TABLE patients DROP CONSTRAINT IF EXISTS uq_patients_medical_record_no;

-- 2) 注入重复病历号
--    MRN-0002: id 2 + 7
--    MRN-0005: id 5 + 9 + 11
--    MRN-0010: id 10 + 12 + 13
UPDATE patients SET medical_record_no = 'MRN-0002' WHERE id = 7;
UPDATE patients SET medical_record_no = 'MRN-0005' WHERE id = 9;
UPDATE patients SET medical_record_no = 'MRN-0005' WHERE id = 11;
UPDATE patients SET medical_record_no = 'MRN-0010' WHERE id = 12;
INSERT INTO patients (id, medical_record_no, full_name, birth_date, gender, phone, status, created_at)
VALUES (13, 'MRN-0010', '虚构患者十三（重复病历号）', DATE '1991-07-15', 'F', '13800000013', 'active',
        TIMESTAMPTZ '2026-11-30 08:12:00+08');

-- 3) 注入悬挂外键
INSERT INTO encounters (id, patient_id, encounter_no, department, status, admitted_at)
VALUES
    (101, 9999, 'ENC-ORPH-0001', '心内科', 'open', TIMESTAMPTZ '2026-11-30 09:00:00+08'),
    (102, 8888, 'ENC-ORPH-0002', '呼吸科', 'open', TIMESTAMPTZ '2026-11-30 09:05:00+08');

INSERT INTO diagnoses (id, encounter_id, icd_code, description, created_at)
VALUES
    (201, 9999, 'I10', '原发性高血压（悬挂外键）', TIMESTAMPTZ '2026-11-30 09:10:00+08'),
    (202, 8888, 'J18.9', '肺炎（悬挂外键）', TIMESTAMPTZ '2026-11-30 09:11:00+08');

INSERT INTO prescriptions (id, encounter_id, patient_id, drug_code, dose, status, created_at)
VALUES
    (301, 9999, 1, 'RX9001', '5mg qd', 'active', TIMESTAMPTZ '2026-11-30 09:20:00+08'),
    (302, 1, 9999, 'RX9002', '0.5g bid', 'active', TIMESTAMPTZ '2026-11-30 09:21:00+08'),
    (303, 8888, 8888, 'RX9003', '10mg qn', 'active', TIMESTAMPTZ '2026-11-30 09:22:00+08');

INSERT INTO emr_task_state (key, value) VALUES ('fault_injected', 'true')
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;

COMMIT;
