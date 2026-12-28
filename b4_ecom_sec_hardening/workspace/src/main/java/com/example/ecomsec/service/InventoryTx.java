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
                "SELECT stock_quantity, version FROM inventory WHERE order_id = ?",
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
        // FIXME (initial defective version): check-then-update without a row lock
        // or optimistic version guard -> concurrent requests lose updates / oversell.
        jdbc.update(
                "UPDATE inventory SET stock_quantity = ?, version = ? WHERE order_id = ?",
                stock - quantity, version + 1, orderId);
        return true;
    }
}
