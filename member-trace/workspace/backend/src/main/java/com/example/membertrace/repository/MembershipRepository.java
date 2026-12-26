package com.example.membertrace.repository;

import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

/**
 * 数据访问层骨架：请在此实现 membership_records / membership_op_logs 的读写。
 *
 * TODO:
 *   - findAll(status, keyword)：按 status 精确过滤、keyword 模糊匹配 member_no/member_name，按 id 升序
 *   - findById(id)
 *   - findByIdForUpdate(id)：SELECT ... FOR UPDATE 行锁
 *   - updateStatus(id, status)：更新状态与 updated_at
 *   - findLogs(membershipId)：按 id 升序返回操作日志
 *   - findByRequestId(membershipId, requestId)：幂等检查
 *   - insertLog(...)：写入审计日志并返回自增主键
 */
@Repository
public class MembershipRepository {

    private final JdbcTemplate jdbcTemplate;

    public MembershipRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public List<MembershipRecord> findAll(String status, String keyword) {
        throw new UnsupportedOperationException("TODO: 实现会籍列表查询");
    }

    public Optional<MembershipRecord> findById(long id) {
        throw new UnsupportedOperationException("TODO: 实现按 id 查询会籍");
    }

    public Optional<MembershipRecord> findByIdForUpdate(long id) {
        throw new UnsupportedOperationException("TODO: 实现 SELECT ... FOR UPDATE 行锁读取");
    }

    public int updateStatus(long id, String status) {
        throw new UnsupportedOperationException("TODO: 实现会籍状态更新");
    }

    public List<MembershipOpLog> findLogs(long membershipId) {
        throw new UnsupportedOperationException("TODO: 实现操作日志查询");
    }

    public Optional<MembershipOpLog> findByRequestId(long membershipId, String requestId) {
        throw new UnsupportedOperationException("TODO: 实现按幂等键查询操作日志");
    }

    public long insertLog(long membershipId, String fromStatus, String toStatus,
                          String operator, String remark, String requestId) {
        throw new UnsupportedOperationException("TODO: 实现操作日志写入并返回主键");
    }
}
