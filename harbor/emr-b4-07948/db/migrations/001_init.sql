-- 001_init.sql
-- 医疗 EMR 基础表结构（PostgreSQL 14+）。
-- 全部数据为主观构造的虚构样例，不含真实患者数据或有效凭证。
BEGIN;

CREATE TABLE patients (
    id                INTEGER PRIMARY KEY,
    medical_record_no TEXT NOT NULL,
    full_name         TEXT NOT NULL,
    birth_date        DATE NOT NULL,
    gender            TEXT NOT NULL CHECK (gender IN ('F', 'M', 'X')),
    phone             TEXT,
    status            TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_patients_medical_record_no UNIQUE (medical_record_no),
    CONSTRAINT ck_patients_mrn_nonempty CHECK (length(trim(medical_record_no)) > 0)
);

CREATE TABLE encounters (
    id           INTEGER PRIMARY KEY,
    patient_id   INTEGER NOT NULL,
    encounter_no TEXT NOT NULL,
    department   TEXT NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('open', 'discharged')),
    admitted_at  TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_encounters_encounter_no UNIQUE (encounter_no),
    CONSTRAINT fk_encounters_patient FOREIGN KEY (patient_id) REFERENCES patients (id)
);

CREATE TABLE diagnoses (
    id           INTEGER PRIMARY KEY,
    encounter_id INTEGER NOT NULL,
    icd_code     TEXT NOT NULL,
    description  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_diagnoses_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id)
);

CREATE TABLE prescriptions (
    id           INTEGER PRIMARY KEY,
    encounter_id INTEGER NOT NULL,
    patient_id   INTEGER NOT NULL,
    drug_code    TEXT NOT NULL,
    dose         TEXT NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('active', 'stopped', 'completed')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_prescriptions_encounter FOREIGN KEY (encounter_id) REFERENCES encounters (id),
    CONSTRAINT fk_prescriptions_patient FOREIGN KEY (patient_id) REFERENCES patients (id)
);

-- 修复审计日志：每一条修复动作都要可追溯（去重、隔离）。
CREATE TABLE emr_repair_log (
    id          BIGSERIAL PRIMARY KEY,
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_id   INTEGER NOT NULL,
    detail      TEXT NOT NULL,
    repaired_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 悬挂外键数据不做物理删除，统一隔离，保留原始字段与隔离原因。
CREATE TABLE encounters_quarantine (
    id             INTEGER PRIMARY KEY,
    patient_id     INTEGER NOT NULL,
    encounter_no   TEXT NOT NULL,
    department     TEXT NOT NULL,
    status         TEXT NOT NULL,
    admitted_at    TIMESTAMPTZ NOT NULL,
    reason         TEXT NOT NULL,
    quarantined_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE diagnoses_quarantine (
    id             INTEGER PRIMARY KEY,
    encounter_id   INTEGER NOT NULL,
    icd_code       TEXT NOT NULL,
    description    TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL,
    reason         TEXT NOT NULL,
    quarantined_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE prescriptions_quarantine (
    id             INTEGER PRIMARY KEY,
    encounter_id   INTEGER NOT NULL,
    patient_id     INTEGER NOT NULL,
    drug_code      TEXT NOT NULL,
    dose           TEXT NOT NULL,
    status         TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL,
    reason         TEXT NOT NULL,
    quarantined_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 任务阶段标记（供脚本/编排器握手使用，不参与判分）。
CREATE TABLE emr_task_state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

COMMIT;
