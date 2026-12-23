-- 002_fault_inject.down.sql
-- 回滚故障注入：删除注入行、恢复病历号、恢复约束。
BEGIN;

DELETE FROM prescriptions WHERE id IN (301, 302, 303);
DELETE FROM diagnoses WHERE id IN (201, 202);
DELETE FROM encounters WHERE id IN (101, 102);
DELETE FROM patients WHERE id = 13;

UPDATE patients SET medical_record_no = 'MRN-0007' WHERE id = 7;
UPDATE patients SET medical_record_no = 'MRN-0009' WHERE id = 9;
UPDATE patients SET medical_record_no = 'MRN-0011' WHERE id = 11;
UPDATE patients SET medical_record_no = 'MRN-0012' WHERE id = 12;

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

COMMIT;
