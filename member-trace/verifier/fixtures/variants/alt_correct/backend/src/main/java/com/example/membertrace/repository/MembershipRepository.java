package com.example.membertrace.repository;

import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.core.namedparam.MapSqlParameterSource;
import org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

/**
 * 不同正确实现（verifier 变体样例）：使用 NamedParameterJdbcTemplate 与命名参数，
 * 更新语句采用带前置状态条件的 CAS 写法，语义与参考解等价。
 */
@Repository
public class MembershipRepository {

    private static final String SELECT_RECORDS =
            "SELECT id, member_no, member_name, level, status, created_at, updated_at FROM membership_records";
    private static final String SELECT_LOGS =
            "SELECT id, membership_id, from_status, to_status, operator, remark, request_id, created_at"
                    + " FROM membership_op_logs";

    private static final RowMapper<MembershipRecord> RECORD_ROW = (rs, i) -> new MembershipRecord(
            rs.getLong("id"),
            rs.getString("member_no"),
            rs.getString("member_name"),
            rs.getString("level"),
            rs.getString("status"),
            rs.getTimestamp("created_at").toInstant().toString(),
            rs.getTimestamp("updated_at").toInstant().toString());

    private static final RowMapper<MembershipOpLog> LOG_ROW = (rs, i) -> new MembershipOpLog(
            rs.getLong("id"),
            rs.getLong("membership_id"),
            rs.getString("from_status"),
            rs.getString("to_status"),
            rs.getString("operator"),
            rs.getString("remark"),
            rs.getString("request_id"),
            rs.getTimestamp("created_at").toInstant().toString());

    private final NamedParameterJdbcTemplate named;

    public MembershipRepository(NamedParameterJdbcTemplate named) {
        this.named = named;
    }

    public List<MembershipRecord> findAll(String status, String keyword) {
        StringBuilder sql = new StringBuilder(SELECT_RECORDS).append(" WHERE 1 = 1");
        MapSqlParameterSource params = new MapSqlParameterSource();
        if (status != null && !status.isBlank()) {
            sql.append(" AND status = :status");
            params.addValue("status", status);
        }
        if (keyword != null && !keyword.isBlank()) {
            sql.append(" AND (member_no LIKE :kw OR member_name LIKE :kw)");
            params.addValue("kw", "%" + keyword.trim() + "%");
        }
        sql.append(" ORDER BY id ASC");
        return named.query(sql.toString(), params, RECORD_ROW);
    }

    public Optional<MembershipRecord> findById(long id) {
        return named.query(
                        SELECT_RECORDS + " WHERE id = :id",
                        new MapSqlParameterSource("id", id),
                        RECORD_ROW)
                .stream()
                .findFirst();
    }

    /** 行锁读取，保证同一会籍的并发流转串行化。 */
    public Optional<MembershipRecord> lockById(long id) {
        return named.query(
                        SELECT_RECORDS + " WHERE id = :id FOR UPDATE",
                        new MapSqlParameterSource("id", id),
                        RECORD_ROW)
                .stream()
                .findFirst();
    }

    /** 条件更新：仅当当前状态仍等于前置状态时更新，返回受影响行数。 */
    public int casStatus(long id, String expectedStatus, String nextStatus) {
        return named.update(
                "UPDATE membership_records SET status = :next, updated_at = CURRENT_TIMESTAMP"
                        + " WHERE id = :id AND status = :expected",
                new MapSqlParameterSource()
                        .addValue("next", nextStatus)
                        .addValue("id", id)
                        .addValue("expected", expectedStatus));
    }

    public List<MembershipOpLog> findLogs(long membershipId) {
        return named.query(
                SELECT_LOGS + " WHERE membership_id = :mid ORDER BY id ASC",
                new MapSqlParameterSource("mid", membershipId),
                LOG_ROW);
    }

    public Optional<MembershipOpLog> findLog(long membershipId, String requestId) {
        return named.query(
                        SELECT_LOGS + " WHERE membership_id = :mid AND request_id = :rid",
                        new MapSqlParameterSource()
                                .addValue("mid", membershipId)
                                .addValue("rid", requestId),
                        LOG_ROW)
                .stream()
                .findFirst();
    }

    /** 在归属事务内追加审计日志，并回填自增主键。 */
    public long addLog(long membershipId, String fromStatus, String toStatus,
                       String operator, String remark, String requestId) {
        KeyHolder keys = new GeneratedKeyHolder();
        MapSqlParameterSource params = new MapSqlParameterSource()
                .addValue("mid", membershipId)
                .addValue("from", fromStatus)
                .addValue("to", toStatus)
                .addValue("operator", operator)
                .addValue("remark", remark)
                .addValue("rid", requestId);
        named.update(
                "INSERT INTO membership_op_logs"
                        + " (membership_id, from_status, to_status, operator, remark, request_id, created_at)"
                        + " VALUES (:mid, :from, :to, :operator, :remark, :rid, CURRENT_TIMESTAMP)",
                params, keys, new String[]{"id"});
        Number id = keys.getKey();
        if (id == null) {
            throw new IllegalStateException("未能获取操作日志主键");
        }
        return id.longValue();
    }
}
