package com.example.ecomsec.service;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Map;

@Service
public class InventoryTx {

    private final JdbcTemplate jdbc;

    public InventoryTx(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Transactional
    public boolean deduct(String orderId, int quantity) {
        if (quantity <= 0) {
            throw new IllegalArgumentException("quantity must be positive");
        }
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT stock_quantity, version FROM inventory WHERE order_id = ? FOR UPDATE",
                orderId);
        if (rows.isEmpty()) {
            return false;
        }
        Map<String, Object> row = rows.get(0);
        int stock = ((Number) row.get("stock_quantity")).intValue();
        int version = ((Number) row.get("version")).intValue();
        if (stock < quantity) {
            return false;
        }
        int newVersion = version + 1;
        int updated = jdbc.update(
                "UPDATE inventory SET stock_quantity = ?, version = ? "
                        + "WHERE order_id = ? AND version = ?",
                stock - quantity, newVersion, orderId, version);
        if (updated != 1) {
            throw new IllegalStateException("inventory version conflict for " + orderId);
        }
        return true;
    }
}
