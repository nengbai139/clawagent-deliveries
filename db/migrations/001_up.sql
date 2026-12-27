-- 001_up.sql — SaaS 多租户数据管道：建 5 张表（PostgreSQL 14+，mock_pg.py 亦可执行）
-- 幂等：IF NOT EXISTS ⇒ 迁移与回填脚本可重复执行。
-- 口径：
--   * usage_events 唯一约束 UNIQUE (tenant_id, event_id) ⇒ 同租户事件去重，重复计 0 次。
--   * 金额列统一 NUMERIC(20,4) ⇒ 四舍五入保留 4 位小数。
--   * DOWN 删除须按外键依赖逆序（见 001_down.sql）。

CREATE TABLE IF NOT EXISTS tenants (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    created_at  TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS plans (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL REFERENCES tenants (id),
    code        TEXT NOT NULL,
    unit_price  NUMERIC(20,4) NOT NULL CHECK (unit_price >= 0),
    currency    CHAR(3) NOT NULL,
    created_at  TIMESTAMP WITH TIME ZONE NOT NULL,
    UNIQUE (tenant_id, code)
);

CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL REFERENCES tenants (id),
    email       TEXT NOT NULL,
    created_at  TIMESTAMP WITH TIME ZONE NOT NULL,
    UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS usage_events (
    id           TEXT PRIMARY KEY,
    tenant_id    TEXT NOT NULL REFERENCES tenants (id),
    event_id     TEXT NOT NULL,
    user_id      TEXT,
    plan_code    TEXT NOT NULL,
    quantity     NUMERIC(20,4) NOT NULL CHECK (quantity > 0),
    amount       NUMERIC(20,4) NOT NULL CHECK (amount >= 0),
    currency     CHAR(3) NOT NULL,
    occurred_at  TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at   TIMESTAMP WITH TIME ZONE NOT NULL,
    UNIQUE (tenant_id, event_id)
);

CREATE TABLE IF NOT EXISTS billing_runs (
    id            TEXT PRIMARY KEY,
    tenant_id     TEXT NOT NULL REFERENCES tenants (id),
    period_start  TIMESTAMP WITH TIME ZONE NOT NULL,
    period_end    TIMESTAMP WITH TIME ZONE NOT NULL,
    event_count   INTEGER NOT NULL CHECK (event_count >= 0),
    total_amount  NUMERIC(20,4) NOT NULL CHECK (total_amount >= 0),
    currency      CHAR(3) NOT NULL,
    status        TEXT NOT NULL,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL,
    UNIQUE (tenant_id, period_start, period_end)
);
