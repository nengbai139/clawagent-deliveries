package com.b5.renewal.service;

import com.b5.renewal.dto.RenewalResponse;
import com.b5.renewal.exception.ApiException;
import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * 独立编写的等价正确实现（用于标准 4 正向对照）：
 * 不用 JPA Repository，而是 JdbcTemplate + TransactionTemplate + SQL SELECT ... FOR UPDATE；
 * 与参考解行为一致（单事务 + 行级锁 + 校验顺序），实现细节不同。
 */
@Service
public class RenewalService {
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactionTemplate;
    private final int renewalDays;

    public RenewalService(JdbcTemplate jdbc, PlatformTransactionManager transactionManager,
                          @Value("${app.renewal-days:30}") int renewalDays) {
        this.jdbc = jdbc;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
        this.renewalDays = renewalDays;
    }

    public RenewalResponse renew(long memberId, int amountCents, Long expectedVersion) {
        return transactionTemplate.execute(status -> doRenew(memberId, amountCents, expectedVersion));
    }

    private RenewalResponse doRenew(long memberId, int amountCents, Long expectedVersion) {
        List<Object[]> rows = jdbc.query(
                "SELECT status, expires_at, version FROM members WHERE id = ? FOR UPDATE",
                (rs, rowNum) -> new Object[] {
                        rs.getString("status"),
                        rs.getTimestamp("expires_at").toLocalDateTime(),
                        rs.getLong("version")
                },
                memberId);
        if (rows.isEmpty()) {
            throw new ApiException(404, "MEMBER_NOT_FOUND", "会员不存在: " + memberId);
        }
        Object[] row = rows.get(0);
        String statusText = (String) row[0];
        LocalDateTime before = (LocalDateTime) row[1];
        long version = (Long) row[2];

        if (!"ACTIVE".equals(statusText)) {
            throw new ApiException(422, "MEMBER_INACTIVE", "会员状态不可续费: " + statusText);
        }
        if (expectedVersion != null && expectedVersion.longValue() != version) {
            throw new ApiException(409, "RENEWAL_CONFLICT", "会员信息已更新，请刷新后重试",
                    Map.of("currentVersion", version));
        }

        LocalDateTime after = before.plusDays(renewalDays);
        LocalDateTime now = LocalDateTime.now().withNano(0);
        String orderNo = "RN-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase();

        jdbc.update(
                "INSERT INTO renewal_orders (order_no, member_id, amount_cents, expires_at_before, "
                        + "expires_at_after, status, created_at) VALUES (?, ?, ?, ?, ?, 'PAID', ?)",
                orderNo, memberId, amountCents, Timestamp.valueOf(before), Timestamp.valueOf(after),
                Timestamp.valueOf(now));
        Long orderId = jdbc.queryForObject(
                "SELECT id FROM renewal_orders WHERE order_no = ?", Long.class, orderNo);
        jdbc.update(
                "INSERT INTO renewal_records (order_id, member_id, expires_at_before, expires_at_after, renewed_at) "
                        + "VALUES (?, ?, ?, ?, ?)",
                orderId, memberId, Timestamp.valueOf(before), Timestamp.valueOf(after), Timestamp.valueOf(now));
        int updated = jdbc.update(
                "UPDATE members SET expires_at = ?, version = ? WHERE id = ?",
                Timestamp.valueOf(after), version + 1, memberId);
        if (updated != 1) {
            throw new IllegalStateException("member update affected " + updated + " rows");
        }
        return new RenewalResponse(orderNo, memberId, amountCents, before, after, version + 1, "PAID");
    }
}
