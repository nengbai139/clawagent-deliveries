-- 正向迁移：创建新表 membership，唯一约束 legacy_id，迁移旧表 12 行数据。
BEGIN;

CREATE TABLE membership (
    id           BIGSERIAL PRIMARY KEY,
    legacy_id    INTEGER NOT NULL,
    display_name VARCHAR(80) NOT NULL,
    total_points INTEGER NOT NULL CHECK (total_points >= 0),
    tier         VARCHAR(20) NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_membership_legacy_id UNIQUE (legacy_id)
);

INSERT INTO membership (legacy_id, display_name, total_points, tier, updated_at)
SELECT legacy_id, member_name, total_points, tier, updated_at
FROM legacy_membership
ORDER BY legacy_id;

COMMIT;
