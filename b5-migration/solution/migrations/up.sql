-- 会籍模块重构迁移：up
-- 事务边界：BEGIN IMMEDIATE 抢写锁（SQLite 的行/写锁），整段脚本原子执行；
-- 任一回填违反 CHECK / UNIQUE / FK 约束时由运行器 ROLLBACK，不留半迁移状态。
-- 幂等：CREATE TABLE IF NOT EXISTS + WHERE NOT EXISTS 回填，空库/重复执行安全。
-- 缺失字段策略：email/remark 原样复制（NULL 保持 NULL），不补造、不替换成空串。

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS membership_tier (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id INTEGER NOT NULL UNIQUE REFERENCES members(id) ON DELETE CASCADE,
  tier_code TEXT NOT NULL CHECK (tier_code IN ('BRONZE', 'SILVER', 'GOLD', 'PLATINUM')),
  legacy_tier TEXT NOT NULL,
  snapshot_email TEXT,
  snapshot_remark TEXT,
  snapshot_joined_at TEXT NOT NULL,
  migrated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS membership_status (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id INTEGER NOT NULL UNIQUE REFERENCES members(id) ON DELETE CASCADE,
  status_code TEXT NOT NULL CHECK (status_code IN ('ACTIVE', 'PAUSED', 'CANCELLED')),
  legacy_status TEXT NOT NULL,
  snapshot_email TEXT,
  snapshot_remark TEXT,
  snapshot_joined_at TEXT NOT NULL,
  migrated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_membership_tier_code ON membership_tier (tier_code);
CREATE INDEX IF NOT EXISTS idx_membership_status_code ON membership_status (status_code);

INSERT INTO membership_tier (
  member_id, tier_code, legacy_tier, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at
)
SELECT
  m.id,
  UPPER(m.tier),
  m.tier,
  m.email,
  m.remark,
  m.joined_at,
  strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM members m
WHERE NOT EXISTS (
  SELECT 1 FROM membership_tier t WHERE t.member_id = m.id
);

INSERT INTO membership_status (
  member_id, status_code, legacy_status, snapshot_email, snapshot_remark, snapshot_joined_at, migrated_at
)
SELECT
  m.id,
  UPPER(m.status),
  m.status,
  m.email,
  m.remark,
  m.joined_at,
  strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
FROM members m
WHERE NOT EXISTS (
  SELECT 1 FROM membership_status s WHERE s.member_id = m.id
);

COMMIT;
