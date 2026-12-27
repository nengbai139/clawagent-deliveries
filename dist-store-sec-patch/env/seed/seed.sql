-- Synthetic seed data for the distributed-storage security-patching benchmark.
-- All users, API keys, nodes, patches, and audit rows below are fabricated.
-- No real production data, credentials, or personal information is included.

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL,
    scopes TEXT NOT NULL,
    allowed_nodes TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    api_key_hash TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS storage_nodes (
    node_key TEXT PRIMARY KEY,
    rack TEXT NOT NULL,
    status TEXT NOT NULL,
    agent_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patch_records (
    id TEXT PRIMARY KEY,
    node_key TEXT NOT NULL,
    patch_version TEXT NOT NULL,
    package_name TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL,
    notes TEXT,
    requested_by TEXT NOT NULL,
    request_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    result TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_patch_records_node_key ON patch_records (node_key);
CREATE INDEX IF NOT EXISTS ix_patch_records_request_id ON patch_records (request_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_request_id ON audit_logs (request_id);

-- API key SHA-256 hashes for synthetic local-use tokens:
--   tok-alice-admin, tok-bob-operator, tok-carol-viewer, tok-dave-disabled
INSERT INTO users (id, username, role, scopes, allowed_nodes, active, api_key_hash) VALUES
('u-alice', 'alice', 'admin', 'patch:write,patch:read,audit:read', '*', TRUE, 'a75a65ba386b3f7ddad499b9d1efbd738fefc1043caeb0bf05d435219952928b'),
('u-bob', 'bob', 'operator', 'patch:write,patch:read', 'node-1,node-2', TRUE, '7ae538a6b382418cc189f40a381836e93b6c7d3af22df0e46369dee52f116d0f'),
('u-carol', 'carol', 'viewer', 'patch:read', '*', TRUE, '2483a7b8aef215f81cc24e74384a88ff227f0c195dc88ff37da24da1f5b4a81c'),
('u-dave', 'dave', 'operator', 'patch:write', 'node-3', FALSE, '71a93d4e09f3a41e3edb917c074830bd994832362d29fa2779d6732d4ddb5a52');

INSERT INTO storage_nodes (node_key, rack, status, agent_version) VALUES
('node-1', 'rack-a', 'healthy', '1.3.9'),
('node-2', 'rack-a', 'healthy', '1.3.9'),
('node-3', 'rack-b', 'degraded', '1.3.8');

INSERT INTO patch_records (id, node_key, patch_version, package_name, checksum_sha256, notes, requested_by, request_id, status, created_at) VALUES
('seed-patch-0001', 'node-1', '1.3.9', 'storage-agent', 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', 'synthetic bootstrap record', 'u-alice', 'seed-bootstrap', 'applied', '2026-01-01T00:00:00+00:00');

INSERT INTO audit_logs (id, request_id, user_id, action, result, detail, created_at) VALUES
('seed-audit-0001', 'seed-bootstrap', 'u-alice', 'patch.apply', 'success', '{"seed": true}', '2026-01-01T00:00:00+00:00');
