-- 0001 init: 医疗 EMR 核心表、容量列与 B-tree 索引。
-- 语法同时兼容 PostgreSQL 14+ 与 SQLite（本地兼容模式）。

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY,
    mrn TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    birth_date TEXT NOT NULL,
    ward TEXT NOT NULL,
    obs_count INTEGER NOT NULL DEFAULT 0,
    last_obs_ts TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS encounters (
    id INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    encounter_type TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    department TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    encounter_id INTEGER NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    observed_at TEXT NOT NULL
);

-- B-tree 索引：热路径按 patient_id 过滤、按 observed_at 排序。
CREATE INDEX IF NOT EXISTS idx_observations_patient_id
    ON observations(patient_id);
CREATE INDEX IF NOT EXISTS idx_observations_patient_observed_at
    ON observations(patient_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_encounters_patient_id
    ON encounters(patient_id);
CREATE INDEX IF NOT EXISTS idx_patients_ward
    ON patients(ward);
