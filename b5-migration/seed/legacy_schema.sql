-- 旧实现（workspace）使用的会籍表结构。
-- 所有数据均为虚构测试数据，无真实生产信息。
CREATE TABLE IF NOT EXISTS members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  member_no TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  tier TEXT NOT NULL CHECK (tier IN ('bronze', 'silver', 'gold', 'platinum')),
  status TEXT NOT NULL CHECK (status IN ('active', 'paused', 'cancelled')),
  joined_at TEXT NOT NULL,
  email TEXT,
  remark TEXT
);

CREATE INDEX IF NOT EXISTS idx_members_tier_status ON members (tier, status);
