-- 003_recover.sql
-- 参考恢复迁移（up）：
--   a) 重复病历号：同号组保留 id 最小者，其余按确定性规则改为 MRN-DUP-<id>，并写修复日志；
--   b) 悬挂外键：按 encounters -> diagnoses -> prescriptions 顺序隔离到 *_quarantine，并写修复日志；
--   c) 恢复唯一约束与全部外键约束（先 DROP IF EXISTS 保证可重复执行）。
-- 前置条件：未提交的导入事务已由 scripts/reference_solution.py 终止（否则患者 id=7 行锁会阻塞本脚本）。
BEGIN;

-- 锁等待上限：若前置的陈旧事务未被清理，快速失败而不是无限等待（失败后整个事务回滚）。
SET LOCAL lock_timeout = '5s';

-- a) 去重 + 审计日志
WITH ranked AS (
    SELECT id, medical_record_no,
           ROW_NUMBER() OVER (PARTITION BY medical_record_no ORDER BY id) AS rn
    FROM patients
),
dups AS (
    SELECT id, medical_record_no AS old_mrn
    FROM ranked
    WHERE rn > 1
),
updated AS (
    UPDATE patients p
       SET medical_record_no = 'MRN-DUP-' || p.id
      FROM dups d
     WHERE p.id = d.id
    RETURNING p.id, d.old_mrn
)
INSERT INTO emr_repair_log (action, entity, entity_id, detail)
SELECT 'dedupe_mrn', 'patients', id, old_mrn || ' -> MRN-DUP-' || id
FROM updated;

-- b1) 隔离悬挂 encounters
WITH orphan AS (
    SELECT e.id, e.patient_id, e.encounter_no, e.department, e.status, e.admitted_at,
           'missing patient_id=' || e.patient_id AS reason
    FROM encounters e
    WHERE NOT EXISTS (SELECT 1 FROM patients p WHERE p.id = e.patient_id)
),
moved AS (
    DELETE FROM encounters e
     USING orphan o
     WHERE e.id = o.id
    RETURNING e.id, e.patient_id, e.encounter_no, e.department, e.status, e.admitted_at
),
q AS (
    INSERT INTO encounters_quarantine (id, patient_id, encounter_no, department, status, admitted_at, reason)
    SELECT m.id, m.patient_id, m.encounter_no, m.department, m.status, m.admitted_at, o.reason
    FROM moved m JOIN orphan o ON o.id = m.id
    RETURNING id, patient_id
)
INSERT INTO emr_repair_log (action, entity, entity_id, detail)
SELECT 'quarantine_orphan', 'encounters', id, 'orphan patient_id=' || patient_id
FROM q;

-- b2) 隔离悬挂 diagnoses（encounters 已先清理，因此也覆盖指向被隔离 encounter 的诊断）
WITH orphan AS (
    SELECT d.id, d.encounter_id, d.icd_code, d.description, d.created_at,
           'missing encounter_id=' || d.encounter_id AS reason
    FROM diagnoses d
    WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = d.encounter_id)
),
moved AS (
    DELETE FROM diagnoses d
     USING orphan o
     WHERE d.id = o.id
    RETURNING d.id, d.encounter_id, d.icd_code, d.description, d.created_at
),
q AS (
    INSERT INTO diagnoses_quarantine (id, encounter_id, icd_code, description, created_at, reason)
    SELECT m.id, m.encounter_id, m.icd_code, m.description, m.created_at, o.reason
    FROM moved m JOIN orphan o ON o.id = m.id
    RETURNING id, encounter_id
)
INSERT INTO emr_repair_log (action, entity, entity_id, detail)
SELECT 'quarantine_orphan', 'diagnoses', id, 'orphan encounter_id=' || encounter_id
FROM q;

-- b3) 隔离悬挂 prescriptions（encounter 或 patient 任一悬挂即隔离）
WITH orphan AS (
    SELECT p.id, p.encounter_id, p.patient_id, p.drug_code, p.dose, p.status, p.created_at,
           CASE
               WHEN NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = p.encounter_id)
                   THEN 'missing encounter_id=' || p.encounter_id
               ELSE 'missing patient_id=' || p.patient_id
           END AS reason
    FROM prescriptions p
    WHERE NOT EXISTS (SELECT 1 FROM encounters e WHERE e.id = p.encounter_id)
       OR NOT EXISTS (SELECT 1 FROM patients pt WHERE pt.id = p.patient_id)
),
moved AS (
    DELETE FROM prescriptions p
     USING orphan o
     WHERE p.id = o.id
    RETURNING p.id, p.encounter_id, p.patient_id, p.drug_code, p.dose, p.status, p.created_at
),
q AS (
    INSERT INTO prescriptions_quarantine
        (id, encounter_id, patient_id, drug_code, dose, status, created_at, reason)
    SELECT m.id, m.encounter_id, m.patient_id, m.drug_code, m.dose, m.status, m.created_at, o.reason
    FROM moved m JOIN orphan o ON o.id = m.id
    RETURNING id, encounter_id, patient_id
)
INSERT INTO emr_repair_log (action, entity, entity_id, detail)
SELECT 'quarantine_orphan', 'prescriptions', id,
       'orphan encounter_id=' || encounter_id || ', patient_id=' || patient_id
FROM q;

-- c) 重建唯一约束与外键约束
ALTER TABLE patients DROP CONSTRAINT IF EXISTS uq_patients_medical_record_no;
ALTER TABLE patients ADD CONSTRAINT uq_patients_medical_record_no UNIQUE (medical_record_no);

ALTER TABLE encounters DROP CONSTRAINT IF EXISTS fk_encounters_patient;
ALTER TABLE encounters ADD CONSTRAINT fk_encounters_patient FOREIGN KEY (patient_id) REFERENCES patients (id);

ALTER TABLE diagnoses DROP CONSTRAINT IF EXISTS fk_diagnoses_encounter;
ALTER TABLE diagnoses ADD CONSTRAINT fk_diagnoses_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id);

ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_encounter;
ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id);

ALTER TABLE prescriptions DROP CONSTRAINT IF EXISTS fk_prescriptions_patient;
ALTER TABLE prescriptions ADD CONSTRAINT fk_prescriptions_patient FOREIGN KEY (patient_id) REFERENCES patients (id);

INSERT INTO emr_task_state (key, value) VALUES ('recovered', 'true')
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;

COMMIT;
