package com.b5.renewal;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationVersion;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ScriptUtils;

class MigrationRollbackTest {

    private static String newUrl() {
        return "jdbc:h2:mem:mig_" + UUID.randomUUID().toString().replace("-", "")
                + ";MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1";
    }

    @Test
    void emptyDbMigratesToLatestAndRollsBack() throws Exception {
        String url = newUrl();
        Flyway.configure().dataSource(url, "sa", "").locations("classpath:db/migration").load().migrate();

        try (Connection conn = DriverManager.getConnection(url, "sa", "")) {
            assertCount(conn, "members", 3);
            assertCount(conn, "renewal_orders", 2);
            assertCount(conn, "renewal_records", 1);
            assertEquals("2", flywayVersion(conn));

            runScript(conn, "db/rollback/V2__seed__down.sql");
            assertCount(conn, "members", 0);
            assertCount(conn, "renewal_orders", 0);
            assertCount(conn, "renewal_records", 0);

            runScript(conn, "db/rollback/V1__init__down.sql");
            assertTableMissing(conn, "members");
        }

        // 回滚后从空库重新迁移应再次成功
        Flyway.configure().dataSource(url, "sa", "").locations("classpath:db/migration").load().migrate();
        try (Connection conn = DriverManager.getConnection(url, "sa", "")) {
            assertCount(conn, "members", 3);
            assertCount(conn, "renewal_orders", 2);
            assertCount(conn, "renewal_records", 1);
        }
    }

    @Test
    void legacyDbAtV1UpgradesToV2ThenRollsBack() throws Exception {
        String url = newUrl();
        Flyway.configure().dataSource(url, "sa", "").locations("classpath:db/migration")
                .target(MigrationVersion.fromVersion("1")).load().migrate();
        try (Connection conn = DriverManager.getConnection(url, "sa", "")) {
            assertEquals("1", flywayVersion(conn));
            assertCount(conn, "members", 0);
            assertCount(conn, "renewal_orders", 0);
        }

        Flyway.configure().dataSource(url, "sa", "").locations("classpath:db/migration").load().migrate();
        try (Connection conn = DriverManager.getConnection(url, "sa", "")) {
            assertEquals("2", flywayVersion(conn));
            assertCount(conn, "members", 3);
            assertCount(conn, "renewal_orders", 2);
            assertCount(conn, "renewal_records", 1);

            runScript(conn, "db/rollback/V2__seed__down.sql");
            runScript(conn, "db/rollback/V1__init__down.sql");
            assertTableMissing(conn, "members");
        }
    }

    private static void runScript(Connection conn, String classpath) {
        ScriptUtils.executeSqlScript(conn, new ClassPathResource(classpath));
    }

    private static String flywayVersion(Connection conn) throws Exception {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery(
                     "SELECT MAX(version) AS v FROM flyway_schema_history WHERE success = TRUE")) {
            rs.next();
            return rs.getString("v");
        }
    }

    private static void assertCount(Connection conn, String table, long expected) throws Exception {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery("SELECT COUNT(*) FROM " + table)) {
            rs.next();
            assertEquals(expected, rs.getLong(1), "row count of " + table);
        }
    }

    private static void assertTableMissing(Connection conn, String table) throws Exception {
        try (Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery(
                     "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE LOWER(TABLE_NAME) = '" + table + "'")) {
            rs.next();
            assertEquals(0, rs.getLong(1), "table should be dropped: " + table);
        }
    }
}
