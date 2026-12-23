-- 回滚迁移：把 membership 当前值按 legacy_id 回写到 legacy_membership，
-- 然后移除新表（恢复迁移前结构，旧表保留 12 行数据）。
BEGIN;

UPDATE legacy_membership AS l
SET member_name  = m.display_name,
    total_points = m.total_points,
    tier         = m.tier,
    updated_at   = m.updated_at
FROM membership AS m
WHERE m.legacy_id = l.legacy_id;

INSERT INTO legacy_membership (legacy_id, member_name, total_points, tier, updated_at)
SELECT m.legacy_id, m.display_name, m.total_points, m.tier, m.updated_at
FROM membership AS m
WHERE NOT EXISTS (
    SELECT 1 FROM legacy_membership AS l WHERE l.legacy_id = m.legacy_id
);

DROP TABLE IF EXISTS membership;
DROP FUNCTION IF EXISTS membership_enforce_points_and_touch();

COMMIT;
