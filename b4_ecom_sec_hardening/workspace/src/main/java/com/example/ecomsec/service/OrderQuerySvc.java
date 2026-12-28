package com.example.ecomsec.service;

import com.example.ecomsec.error.ForbiddenException;
import com.example.ecomsec.error.OrderNotFoundException;
import com.example.ecomsec.error.UnauthorizedException;
import com.example.ecomsec.model.OrderView;
import com.example.ecomsec.util.PiiMaskUtil;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;

@Service
public class OrderQuerySvc {
    private static final Logger log = LoggerFactory.getLogger(OrderQuerySvc.class);

    private final JdbcTemplate jdbc;
    private final PiiMaskUtil piiMaskUtil;

    public OrderQuerySvc(JdbcTemplate jdbc, PiiMaskUtil piiMaskUtil) {
        this.jdbc = jdbc;
        this.piiMaskUtil = piiMaskUtil;
    }

    public OrderView getOrder(String orderId, String currentUserId) {
        if (currentUserId == null || currentUserId.isBlank()) {
            throw new UnauthorizedException();
        }
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT order_id, buyer_id, order_amount_cents, status, pii_phone_encrypted "
                        + "FROM orders WHERE order_id = ?", orderId);
        if (rows.isEmpty()) {
            throw new OrderNotFoundException(orderId);
        }
        Map<String, Object> row = rows.get(0);
        String owner = (String) row.get("buyer_id");
        // FIXME (initial defective version): object-level authorization is missing.
        // Any authenticated user can read any order by its order_id.
        return new OrderView(
                (String) row.get("order_id"),
                owner,
                ((Number) row.get("order_amount_cents")).longValue(),
                (String) row.get("status"),
                (String) row.get("pii_phone_encrypted"));
    }

    public void saveBuyerPhone(String orderId, String rawPhone) {
        String masked = piiMaskUtil.maskPhone(rawPhone);
        int updated = jdbc.update(
                "UPDATE orders SET pii_phone_encrypted = ? WHERE order_id = ?",
                masked, orderId);
        if (updated == 0) {
            throw new OrderNotFoundException(orderId);
        }
        log.info("saved buyer phone for order {}: {}", orderId, piiMaskUtil.maskForLog(rawPhone));
    }
}
