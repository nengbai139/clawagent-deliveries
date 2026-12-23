-- 错误实现：建表并迁移数据，但遗漏 legacy_id 唯一约束（规避测试的常见缺陷）。
BEGIN;

CREATE TABLE membership (
    id           BIGSERIAL PRIMARY KEY,
    legacy_id    INTEGER NOT NULL,
    display_name VARCHAR(80) NOT NULL,
    total_points INTEGER NOT NULL CHECK (total_points >= 0),
    tier         VARCHAR(20) NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO membership (legacy_id, display_name, total_points, tier, updated_at)
SELECT legacy_id, member_name, total_points, tier, updated_at
FROM legacy_membership
ORDER BY legacy_id;

COMMIT;
