-- 等价正确实现：回写旧表后移除新表，函数名与参考解不同。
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
DROP FUNCTION IF EXISTS alt_touch_membership();

COMMIT;
