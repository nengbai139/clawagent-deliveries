package com.example.ecomsec;

import javax.sql.DataSource;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.stream.Collectors;

final class TestSchema {
    private TestSchema() {
    }

    static void reset(DataSource dataSource) throws Exception {
        try (Connection c = dataSource.getConnection(); Statement st = c.createStatement()) {
            st.execute("DROP TABLE IF EXISTS inventory CASCADE");
            st.execute("DROP TABLE IF EXISTS orders CASCADE");
        }
        runSqlFile(dataSource, Path.of("db", "migrations", "V1__schema.sql"));
        Path v2 = Path.of("db", "migrations", "V2__fix.sql");
        if (Files.exists(v2)) {
            runSqlFile(dataSource, v2);
        }
    }

    private static void runSqlFile(DataSource dataSource, Path path) throws Exception {
        String sql = Files.readString(path, StandardCharsets.UTF_8).lines()
                .filter(line -> !line.trim().startsWith("--"))
                .collect(Collectors.joining("\n"));
        try (Connection c = dataSource.getConnection(); Statement st = c.createStatement()) {
            for (String part : sql.split(";")) {
                String statement = part.trim();
                if (!statement.isEmpty()) {
                    st.execute(statement);
                }
            }
        }
    }

    static void insertOrder(DataSource dataSource, String orderId, String buyerId,
                            long amountCents, String status, String encryptedPhone) throws Exception {
        String sql = "INSERT INTO orders (order_id, buyer_id, order_amount_cents, status, pii_phone_encrypted) "
                + "VALUES (?, ?, ?, ?, ?)";
        try (Connection c = dataSource.getConnection(); PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setString(1, orderId);
            ps.setString(2, buyerId);
            ps.setLong(3, amountCents);
            ps.setString(4, status);
            ps.setString(5, encryptedPhone);
            ps.executeUpdate();
        }
    }

    static void insertInventory(DataSource dataSource, String orderId, int stock, int version) throws Exception {
        String sql = "INSERT INTO inventory (order_id, stock_quantity, version) VALUES (?, ?, ?)";
        try (Connection c = dataSource.getConnection(); PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setString(1, orderId);
            ps.setInt(2, stock);
            ps.setInt(3, version);
            ps.executeUpdate();
        }
    }
}
