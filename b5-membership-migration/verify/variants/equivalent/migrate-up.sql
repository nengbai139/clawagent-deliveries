-- 等价正确实现：列顺序不同，约束通过 ALTER TABLE 单独添加。
BEGIN;

CREATE TABLE membership (
    display_name VARCHAR(80) NOT NULL,
    total_points INTEGER NOT NULL CHECK (total_points >= 0),
    tier         VARCHAR(20) NOT NULL,
    legacy_id    INTEGER NOT NULL,
    id           BIGSERIAL PRIMARY KEY,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE membership
    ADD CONSTRAINT membership_legacy_id_key UNIQUE (legacy_id);

INSERT INTO membership (display_name, total_points, tier, legacy_id, updated_at)
SELECT member_name, total_points, tier, legacy_id, updated_at
FROM legacy_membership
ORDER BY legacy_id;

COMMIT;
