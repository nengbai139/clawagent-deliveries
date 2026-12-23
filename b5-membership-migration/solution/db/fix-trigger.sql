-- 修复/补齐 membership 写入行为：
-- 1) UPDATE 时自动刷新 updated_at；
-- 2) 拒绝负积分（与 CHECK 约束双保险）。
BEGIN;

CREATE OR REPLACE FUNCTION membership_enforce_points_and_touch()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.total_points < 0 THEN
        RAISE EXCEPTION 'total_points must be non-negative'
            USING ERRCODE = '23514';
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_membership_enforce ON membership;
CREATE TRIGGER trg_membership_enforce
BEFORE UPDATE ON membership
FOR EACH ROW
EXECUTE FUNCTION membership_enforce_points_and_touch();

COMMIT;
