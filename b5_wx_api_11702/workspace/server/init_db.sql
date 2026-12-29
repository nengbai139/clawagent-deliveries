-- 独立建库脚本（与 migrations/V1__init.sql 等价，便于 sqlite3 CLI 手工初始化）
-- 用法：sqlite3 members.db < server/init_db.sql

CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    openid TEXT NOT NULL UNIQUE,
    level TEXT NOT NULL,
    points INTEGER NOT NULL DEFAULT 0 CHECK (points >= 0),
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_members_points ON members (points DESC, id ASC);

INSERT OR IGNORE INTO members (openid, level, points, updated_at) VALUES
    ('openid-demo-001', 'bronze',   120,  '2026-01-01T00:00:00Z'),
    ('openid-demo-002', 'silver',   880,  '2026-01-02T00:00:00Z'),
    ('openid-demo-003', 'gold',     560,  '2026-01-03T00:00:00Z'),
    ('openid-demo-004', 'platinum', 1320, '2026-01-04T00:00:00Z'),
    ('openid-demo-005', 'diamond',  1980, '2026-01-05T00:00:00Z'),
    ('openid-demo-006', 'silver',   640,  '2026-01-06T00:00:00Z'),
    ('openid-demo-007', 'gold',     880,  '2026-01-07T00:00:00Z');
