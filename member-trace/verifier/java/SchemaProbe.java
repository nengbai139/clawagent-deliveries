import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/**
 * 独立于参考解的迁移探针：
 *   probe <jdbcUrl> <user> <password> <sqlFile>   在空库执行迁移 SQL 并输出结构 JSON
 *   create-db <adminJdbcUrl> <user> <password> <db> [charset]
 *   drop-db <adminJdbcUrl> <user> <password> <db>
 */
public class SchemaProbe {

    private static final String[] TABLES = {"membership_records", "membership_op_logs"};

    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("usage: SchemaProbe <probe|create-db|drop-db> ...");
            System.exit(2);
        }
        switch (args[0]) {
            case "probe" -> probe(args);
            case "create-db" -> createDb(args);
            case "drop-db" -> dropDb(args);
            default -> {
                System.err.println("unknown command: " + args[0]);
                System.exit(2);
            }
        }
    }

    private static void probe(String[] args) throws Exception {
        if (args.length < 5) {
            System.err.println("usage: SchemaProbe probe <jdbcUrl> <user> <password> <sqlFile>");
            System.exit(2);
        }
        String jdbcUrl = args[1];
        String user = args[2];
        String password = args[3];
        String sqlFile = args[4];

        String sql = Files.readString(Path.of(sqlFile), StandardCharsets.UTF_8);
        String cleaned = sql.replaceAll("(?m)^\\s*--.*$", "");
        try (Connection conn = DriverManager.getConnection(jdbcUrl, user, password)) {
            conn.setAutoCommit(true);
            for (String raw : cleaned.split(";")) {
                String stmt = raw.trim();
                if (stmt.isEmpty()) {
                    continue;
                }
                try (Statement st = conn.createStatement()) {
                    st.execute(stmt);
                }
            }
            String json = inspect(conn);
            System.out.println(json);
        }
    }

    private static void createDb(String[] args) throws Exception {
        if (args.length < 5) {
            System.err.println("usage: SchemaProbe create-db <adminJdbcUrl> <user> <password> <db>");
            System.exit(2);
        }
        String db = requireIdentifier(args[4]);
        try (Connection conn = DriverManager.getConnection(args[1], args[2], args[3]);
             Statement st = conn.createStatement()) {
            st.execute("DROP DATABASE IF EXISTS " + db);
            st.execute("CREATE DATABASE " + db + " CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci");
        }
        System.out.println("{\"ok\":true,\"database\":" + jstr(db) + "}");
    }

    private static void dropDb(String[] args) throws Exception {
        if (args.length < 5) {
            System.err.println("usage: SchemaProbe drop-db <adminJdbcUrl> <user> <password> <db>");
            System.exit(2);
        }
        String db = requireIdentifier(args[4]);
        try (Connection conn = DriverManager.getConnection(args[1], args[2], args[3]);
             Statement st = conn.createStatement()) {
            st.execute("DROP DATABASE IF EXISTS " + db);
        }
        System.out.println("{\"ok\":true,\"database\":" + jstr(db) + "}");
    }

    private static String requireIdentifier(String value) {
        if (value == null || !value.matches("[A-Za-z0-9_]+")) {
            throw new IllegalArgumentException("unsafe identifier: " + value);
        }
        return value;
    }

    private static final class Scope {
        String catalog;
        String schema;
    }

    private static Scope locate(DatabaseMetaData md, Connection conn, String table) throws SQLException {
        Scope direct = new Scope();
        direct.catalog = conn.getCatalog();
        try {
            direct.schema = conn.getSchema();
        } catch (Throwable ignored) {
            direct.schema = null;
        }
        if (tableExists(md, direct, table)) {
            return direct;
        }
        try (ResultSet rs = md.getTables(null, null, "%", new String[]{"TABLE"})) {
            while (rs.next()) {
                String name = rs.getString("TABLE_NAME");
                String schem = rs.getString("TABLE_SCHEM");
                if (name != null && name.equalsIgnoreCase(table) && !isSystemSchema(schem)) {
                    Scope scope = new Scope();
                    scope.catalog = rs.getString("TABLE_CAT");
                    scope.schema = schem;
                    return scope;
                }
            }
        }
        return direct;
    }

    private static boolean tableExists(DatabaseMetaData md, Scope scope, String table) throws SQLException {
        try (ResultSet rs = md.getTables(scope.catalog, scope.schema, "%", new String[]{"TABLE"})) {
            while (rs.next()) {
                String name = rs.getString("TABLE_NAME");
                if (name != null && name.equalsIgnoreCase(table)) {
                    return true;
                }
            }
        }
        return false;
    }

    private static boolean isSystemSchema(String schema) {
        if (schema == null) {
            return false;
        }
        String s = schema.toUpperCase(Locale.ROOT);
        return s.contains("INFORMATION_SCHEMA") || s.startsWith("PG_") || s.equals("SYS") || s.equals("MYSQL");
    }

    private static String inspect(Connection conn) throws SQLException {
        DatabaseMetaData md = conn.getMetaData();
        StringBuilder json = new StringBuilder();
        json.append("{\"tables\":{");
        boolean firstTable = true;
        Map<String, Long> counts = new LinkedHashMap<>();

        for (String table : TABLES) {
            Scope scope = locate(md, conn, table);
            List<Map<String, Object>> columns = new ArrayList<>();
            try (ResultSet rs = md.getColumns(scope.catalog, scope.schema, "%", "%")) {
                while (rs.next()) {
                    if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                        continue;
                    }
                    if (scope.catalog != null && rs.getString("TABLE_CAT") != null
                            && !scope.catalog.equalsIgnoreCase(rs.getString("TABLE_CAT"))) {
                        continue;
                    }
                    Map<String, Object> col = new LinkedHashMap<>();
                    col.put("name", rs.getString("COLUMN_NAME").toLowerCase(Locale.ROOT));
                    col.put("type", rs.getString("TYPE_NAME").toUpperCase(Locale.ROOT));
                    col.put("nullable", rs.getInt("NULLABLE") != DatabaseMetaData.columnNoNulls);
                    col.put("_ordinal", rs.getInt("ORDINAL_POSITION"));
                    columns.add(col);
                }
            }
            if (columns.isEmpty()) {
                try (ResultSet rs = md.getColumns(null, null, "%", "%")) {
                    while (rs.next()) {
                        if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                            continue;
                        }
                        String cat = rs.getString("TABLE_CAT");
                        if (scope.catalog != null && cat != null && !scope.catalog.equalsIgnoreCase(cat)) {
                            continue;
                        }
                        Map<String, Object> col = new LinkedHashMap<>();
                        col.put("name", rs.getString("COLUMN_NAME").toLowerCase(Locale.ROOT));
                        col.put("type", rs.getString("TYPE_NAME").toUpperCase(Locale.ROOT));
                        col.put("nullable", rs.getInt("NULLABLE") != DatabaseMetaData.columnNoNulls);
                        col.put("_ordinal", rs.getInt("ORDINAL_POSITION"));
                        columns.add(col);
                    }
                }
            }
            columns.sort(Comparator.comparingInt(c -> (Integer) c.get("_ordinal")));
            for (Map<String, Object> col : columns) {
                col.remove("_ordinal");
            }

            List<String> pk = new ArrayList<>();
            TreeMap<Integer, String> pkOrder = new TreeMap<>();
            try (ResultSet rs = md.getPrimaryKeys(scope.catalog, scope.schema, table)) {
                while (rs.next()) {
                    if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                        continue;
                    }
                    pkOrder.put(rs.getInt("KEY_SEQ"), rs.getString("COLUMN_NAME").toLowerCase(Locale.ROOT));
                }
            }
            if (pkOrder.isEmpty()) {
                try (ResultSet rs = md.getPrimaryKeys(null, null, table)) {
                    while (rs.next()) {
                        if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                            continue;
                        }
                        pkOrder.put(rs.getInt("KEY_SEQ"), rs.getString("COLUMN_NAME").toLowerCase(Locale.ROOT));
                    }
                }
            }
            pk.addAll(pkOrder.values());

            TreeMap<String, Map<String, Object>> indexes = new TreeMap<>();
            try (ResultSet rs = md.getIndexInfo(scope.catalog, scope.schema, table, false, false)) {
                while (rs.next()) {
                    if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                        continue;
                    }
                    String indexName = rs.getString("INDEX_NAME");
                    String colName = rs.getString("COLUMN_NAME");
                    if (indexName == null || colName == null) {
                        continue;
                    }
                    boolean unique = !rs.getBoolean("NON_UNIQUE");
                    int ordinal = rs.getInt("ORDINAL_POSITION");
                    Map<String, Object> idx = indexes.computeIfAbsent(indexName, k -> {
                        Map<String, Object> m = new LinkedHashMap<>();
                        m.put("unique", unique);
                        m.put("cols", new TreeMap<Integer, String>());
                        return m;
                    });
                    @SuppressWarnings("unchecked")
                    TreeMap<Integer, String> cols = (TreeMap<Integer, String>) idx.get("cols");
                    cols.put(ordinal, colName.toLowerCase(Locale.ROOT));
                }
            }
            if (indexes.isEmpty()) {
                try (ResultSet rs = md.getIndexInfo(null, null, table, false, false)) {
                    while (rs.next()) {
                        if (!table.equalsIgnoreCase(rs.getString("TABLE_NAME"))) {
                            continue;
                        }
                        String indexName = rs.getString("INDEX_NAME");
                        String colName = rs.getString("COLUMN_NAME");
                        if (indexName == null || colName == null) {
                            continue;
                        }
                        boolean unique = !rs.getBoolean("NON_UNIQUE");
                        int ordinal = rs.getInt("ORDINAL_POSITION");
                        Map<String, Object> idx = indexes.computeIfAbsent(indexName, k -> {
                            Map<String, Object> m = new LinkedHashMap<>();
                            m.put("unique", unique);
                            m.put("cols", new TreeMap<Integer, String>());
                            return m;
                        });
                        @SuppressWarnings("unchecked")
                        TreeMap<Integer, String> cols = (TreeMap<Integer, String>) idx.get("cols");
                        cols.put(ordinal, colName.toLowerCase(Locale.ROOT));
                    }
                }
            }
            List<List<String>> uniqueKeys = new ArrayList<>();
            for (Map.Entry<String, Map<String, Object>> entry : indexes.entrySet()) {
                if (!Boolean.TRUE.equals(entry.getValue().get("unique"))) {
                    continue;
                }
                @SuppressWarnings("unchecked")
                TreeMap<Integer, String> cols = (TreeMap<Integer, String>) entry.getValue().get("cols");
                List<String> colList = new ArrayList<>(cols.values());
                if (!colList.isEmpty() && !colList.equals(pk)) {
                    uniqueKeys.add(colList);
                }
            }
            uniqueKeys.sort(Comparator.comparing(k -> String.join(",", k)));

            Map<String, TreeMap<Integer, String>> fkRows = new TreeMap<>();
            Map<String, String> fkRefTable = new TreeMap<>();
            try (ResultSet rs = md.getImportedKeys(scope.catalog, scope.schema, table)) {
                while (rs.next()) {
                    String pkTable = rs.getString("PKTABLE_NAME");
                    if (pkTable == null || !table.equalsIgnoreCase(rs.getString("FKTABLE_NAME"))) {
                        continue;
                    }
                    String fkName = rs.getString("FK_NAME");
                    if (fkName == null) {
                        fkName = pkTable + ":" + rs.getString("FKCOLUMN_NAME");
                    }
                    fkRefTable.put(fkName, pkTable.toLowerCase(Locale.ROOT));
                    fkRows.computeIfAbsent(fkName, k -> new TreeMap<>())
                            .put(rs.getInt("KEY_SEQ"), rs.getString("FKCOLUMN_NAME").toLowerCase(Locale.ROOT)
                                    + "->" + rs.getString("PKCOLUMN_NAME").toLowerCase(Locale.ROOT));
                }
            }
            if (fkRows.isEmpty()) {
                try (ResultSet rs = md.getImportedKeys(null, null, table)) {
                    while (rs.next()) {
                        String pkTable = rs.getString("PKTABLE_NAME");
                        if (pkTable == null || !table.equalsIgnoreCase(rs.getString("FKTABLE_NAME"))) {
                            continue;
                        }
                        String fkName = rs.getString("FK_NAME");
                        if (fkName == null) {
                            fkName = pkTable + ":" + rs.getString("FKCOLUMN_NAME");
                        }
                        fkRefTable.put(fkName, pkTable.toLowerCase(Locale.ROOT));
                        fkRows.computeIfAbsent(fkName, k -> new TreeMap<>())
                                .put(rs.getInt("KEY_SEQ"), rs.getString("FKCOLUMN_NAME").toLowerCase(Locale.ROOT)
                                        + "->" + rs.getString("PKCOLUMN_NAME").toLowerCase(Locale.ROOT));
                    }
                }
            }
            List<Map<String, Object>> foreignKeys = new ArrayList<>();
            List<String> fkNames = new ArrayList<>(fkRows.keySet());
            fkNames.sort(Comparator.comparing(k -> String.join(",", fkRows.get(k).values())));
            for (String fkName : fkNames) {
                List<String> cols = new ArrayList<>();
                List<String> refCols = new ArrayList<>();
                for (String pair : fkRows.get(fkName).values()) {
                    String[] parts = pair.split("->");
                    cols.add(parts[0]);
                    refCols.add(parts[1]);
                }
                Map<String, Object> fk = new LinkedHashMap<>();
                fk.put("columns", cols);
                fk.put("refTable", fkRefTable.get(fkName));
                fk.put("refColumns", refCols);
                foreignKeys.add(fk);
            }

            long count = -1L;
            try (Statement st = conn.createStatement();
                 ResultSet rs = st.executeQuery("SELECT COUNT(*) FROM " + table)) {
                if (rs.next()) {
                    count = rs.getLong(1);
                }
            } catch (SQLException ignored) {
                count = -1L;
            }
            counts.put(table, count);

            if (!firstTable) {
                json.append(',');
            }
            firstTable = false;
            json.append(jstr(table)).append(":{");
            json.append("\"columns\":[");
            for (int i = 0; i < columns.size(); i++) {
                if (i > 0) {
                    json.append(',');
                }
                Map<String, Object> col = columns.get(i);
                json.append("{\"name\":").append(jstr((String) col.get("name")))
                        .append(",\"type\":").append(jstr((String) col.get("type")))
                        .append(",\"nullable\":").append(col.get("nullable"))
                        .append('}');
            }
            json.append("],\"primaryKey\":").append(jstrList(pk));
            json.append(",\"uniqueKeys\":[");
            for (int i = 0; i < uniqueKeys.size(); i++) {
                if (i > 0) {
                    json.append(',');
                }
                json.append(jstrList(uniqueKeys.get(i)));
            }
            json.append("],\"foreignKeys\":[");
            for (int i = 0; i < foreignKeys.size(); i++) {
                if (i > 0) {
                    json.append(',');
                }
                Map<String, Object> fk = foreignKeys.get(i);
                @SuppressWarnings("unchecked")
                List<String> fkCols = (List<String>) fk.get("columns");
                @SuppressWarnings("unchecked")
                List<String> refCols = (List<String>) fk.get("refColumns");
                json.append("{\"columns\":").append(jstrList(fkCols))
                        .append(",\"refTable\":").append(jstr((String) fk.get("refTable")))
                        .append(",\"refColumns\":").append(jstrList(refCols))
                        .append('}');
            }
            json.append("]}");
        }
        json.append("},\"seedCounts\":{");
        boolean first = true;
        for (Map.Entry<String, Long> entry : counts.entrySet()) {
            if (!first) {
                json.append(',');
            }
            first = false;
            json.append(jstr(entry.getKey())).append(':').append(entry.getValue());
        }
        json.append("}}");
        return json.toString();
    }

    private static String jstrList(List<String> items) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < items.size(); i++) {
            if (i > 0) {
                sb.append(',');
            }
            sb.append(jstr(items.get(i)));
        }
        sb.append(']');
        return sb.toString();
    }

    private static String jstr(String value) {
        if (value == null) {
            return "null";
        }
        StringBuilder sb = new StringBuilder("\"");
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            switch (c) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
                }
            }
        }
        sb.append('"');
        return sb.toString();
    }
}
