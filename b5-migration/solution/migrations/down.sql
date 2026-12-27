-- 会籍模块重构迁移：down（反向删表回滚）
-- members 旧表与旧数据不做任何修改，因此回滚后旧查询结果与迁移前完全一致。
-- 幂等：DROP TABLE IF EXISTS，空库或重复 down 均安全。

BEGIN IMMEDIATE;

DROP TABLE IF EXISTS membership_status;
DROP TABLE IF EXISTS membership_tier;

COMMIT;
