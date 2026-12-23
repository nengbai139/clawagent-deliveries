-- 等价正确实现：函数/触发器名称不同，行为一致。
BEGIN;

CREATE OR REPLACE FUNCTION alt_touch_membership()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.total_points < 0 THEN
        RAISE EXCEPTION 'negative points' USING ERRCODE = '23514';
    END IF;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END;
$$;

CREATE TRIGGER alt_membership_touch
BEFORE UPDATE ON membership
FOR EACH ROW
EXECUTE FUNCTION alt_touch_membership();

COMMIT;
