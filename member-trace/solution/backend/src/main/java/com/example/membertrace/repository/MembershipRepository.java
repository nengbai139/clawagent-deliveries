package com.example.membertrace.repository;

import com.example.membertrace.model.MembershipOpLog;
import com.example.membertrace.model.MembershipRecord;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Repository;

import java.sql.PreparedStatement;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Repository
public class MembershipRepository {

    private static final String RECORD_COLUMNS =
            "id, member_no, member_name, level, status, created_at, updated_at";
    private static final String LOG_COLUMNS =
            "id, membership_id, from_status, to_status, operator, remark, request_id, created_at";

    private static final RowMapper<MembershipRecord> RECORD_MAPPER = (rs, rowNum) -> new MembershipRecord(
            rs.getLong("id"),
            rs.getString("member_no"),
            rs.getString("member_name"),
            rs.getString("level"),
            rs.getString("status"),
            rs.getTimestamp("created_at").toInstant().toString(),
            rs.getTimestamp("updated_at").toInstant().toString()
    );

    private static final RowMapper<MembershipOpLog> LOG_MAPPER = (rs, rowNum) -> new MembershipOpLog(
            rs.getLong("id"),
            rs.getLong("membership_id"),
            rs.getString("from_status"),
            rs.getString("to_status"),
            rs.getString("operator"),
            rs.getString("remark"),
            rs.getString("request_id"),
            rs.getTimestamp("created_at").toInstant().toString()
    );

    private final JdbcTemplate jdbcTemplate;

    public MembershipRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public List<MembershipRecord> findAll(String status, String keyword) {
        StringBuilder sql = new StringBuilder("SELECT ").append(RECORD_COLUMNS)
                .append(" FROM membership_records WHERE 1 = 1");
        List<Object> args = new ArrayList<>();
        if (status != null && !status.isBlank()) {
            sql.append(" AND status = ?");
            args.add(status);
        }
        if (keyword != null && !keyword.isBlank()) {
            String like = "%" + keyword.trim() + "%";
            sql.append(" AND (member_no LIKE ? OR member_name LIKE ?)");
            args.add(like);
            args.add(like);
        }
        sql.append(" ORDER BY id ASC");
        return jdbcTemplate.query(sql.toString(), RECORD_MAPPER, args.toArray());
    }

    public Optional<MembershipRecord> findById(long id) {
        List<MembershipRecord> rows = jdbcTemplate.query(
                "SELECT " + RECORD_COLUMNS + " FROM membership_records WHERE id = ?",
                RECORD_MAPPER, id);
        return rows.stream().findFirst();
    }

    /** 行锁读取：事务内阻塞同一会籍的并发流转，保证校验与写入串行化。 */
    public Optional<MembershipRecord> findByIdForUpdate(long id) {
        List<MembershipRecord> rows = jdbcTemplate.query(
                "SELECT " + RECORD_COLUMNS + " FROM membership_records WHERE id = ? FOR UPDATE",
                RECORD_MAPPER, id);
        return rows.stream().findFirst();
    }

    public int updateStatus(long id, String status) {
        return jdbcTemplate.update(
                "UPDATE membership_records SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                status, id);
    }

    public List<MembershipOpLog> findLogs(long membershipId) {
        return jdbcTemplate.query(
                "SELECT " + LOG_COLUMNS + " FROM membership_op_logs WHERE membership_id = ? ORDER BY id ASC",
                LOG_MAPPER, membershipId);
    }

    public Optional<MembershipOpLog> findByRequestId(long membershipId, String requestId) {
        List<MembershipOpLog> rows = jdbcTemplate.query(
                "SELECT " + LOG_COLUMNS + " FROM membership_op_logs WHERE membership_id = ? AND request_id = ?",
                LOG_MAPPER, membershipId, requestId);
        return rows.stream().findFirst();
    }

    public long insertLog(long membershipId, String fromStatus, String toStatus,
                          String operator, String remark, String requestId) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement ps = connection.prepareStatement(
                    "INSERT INTO membership_op_logs "
                            + "(membership_id, from_status, to_status, operator, remark, request_id, created_at) "
                            + "VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                    new String[]{"id"});
            ps.setLong(1, membershipId);
            ps.setString(2, fromStatus);
            ps.setString(3, toStatus);
            ps.setString(4, operator);
            ps.setString(5, remark);
            ps.setString(6, requestId);
            return ps;
        }, keyHolder);
        Number key = null;
        if (!keyHolder.getKeyList().isEmpty()) {
            Map<String, Object> row = keyHolder.getKeyList().get(0);
            Object value = row.get("id");
            if (value == null) {
                value = row.get("ID");
            }
            if (value == null && row.size() == 1) {
                value = row.values().iterator().next();
            }
            if (value instanceof Number number) {
                key = number;
            }
        }
        if (key == null) {
            throw new IllegalStateException("未能获取操作日志主键");
        }
        return key.longValue();
    }
}
