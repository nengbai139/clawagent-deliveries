-- 会员管理：会籍状态流转与操作审计追溯
-- 同时兼容 MySQL 8.0 与 H2 2.x（MODE=MySQL）

CREATE TABLE membership_records (
    id BIGINT NOT NULL AUTO_INCREMENT,
    member_no VARCHAR(32) NOT NULL,
    member_name VARCHAR(64) NOT NULL,
    level VARCHAR(16) NOT NULL,
    status VARCHAR(16) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uk_membership_records_member_no UNIQUE (member_no),
    CONSTRAINT chk_membership_records_level CHECK (level IN ('SILVER', 'GOLD', 'PLATINUM')),
    CONSTRAINT chk_membership_records_status CHECK (status IN ('ACTIVE', 'FROZEN', 'CANCELLED'))
);

CREATE TABLE membership_op_logs (
    id BIGINT NOT NULL AUTO_INCREMENT,
    membership_id BIGINT NOT NULL,
    from_status VARCHAR(16) NOT NULL,
    to_status VARCHAR(16) NOT NULL,
    operator VARCHAR(64) NOT NULL,
    remark VARCHAR(255),
    request_id VARCHAR(64) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uk_membership_op_logs_membership_request UNIQUE (membership_id, request_id),
    CONSTRAINT fk_membership_op_logs_membership FOREIGN KEY (membership_id) REFERENCES membership_records (id),
    CONSTRAINT chk_membership_op_logs_from CHECK (from_status IN ('ACTIVE', 'FROZEN', 'CANCELLED')),
    CONSTRAINT chk_membership_op_logs_to CHECK (to_status IN ('ACTIVE', 'FROZEN', 'CANCELLED'))
);

CREATE INDEX idx_membership_op_logs_membership_id ON membership_op_logs (membership_id);

-- 虚构种子数据：3 条会籍记录 + 1 条历史操作日志
INSERT INTO membership_records (member_no, member_name, level, status, created_at, updated_at) VALUES
    ('M-1001', '林晓（虚构）', 'GOLD', 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
    ('M-1002', '周远（虚构）', 'SILVER', 'FROZEN', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP),
    ('M-1003', '陈默（虚构）', 'PLATINUM', 'CANCELLED', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP);

INSERT INTO membership_op_logs (membership_id, from_status, to_status, operator, remark, request_id, created_at) VALUES
    (2, 'ACTIVE', 'FROZEN', 'system-seed', '初始数据：会籍冻结', 'seed-log-0002', CURRENT_TIMESTAMP);
