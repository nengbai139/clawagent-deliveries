import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.Statement;

/**
 * Verifier 自带的 SQL 探针：连接被测应用的数据库（H2 文件库或 MySQL 8），逐行输出 JSON，供 Python 断言。
 * usage: SqlTool <jdbcUrl> <sql> [user] [password]
 */
public class SqlTool {
    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("usage: SqlTool <jdbcUrl> <sql> [user] [password]");
            System.exit(2);
        }
        String url = args[0];
        String sql = args[1];
        String user = args.length >= 3 ? args[2] : "sa";
        String password = args.length >= 4 ? args[3] : "";
        try (Connection conn = DriverManager.getConnection(url, user, password);
             Statement st = conn.createStatement()) {
            boolean hasResult = st.execute(sql);
            if (!hasResult) {
                return;
            }
            try (ResultSet rs = st.getResultSet()) {
                ResultSetMetaData md = rs.getMetaData();
                int n = md.getColumnCount();
                while (rs.next()) {
                    StringBuilder sb = new StringBuilder("{");
                    for (int i = 1; i <= n; i++) {
                        if (i > 1) sb.append(',');
                        String col = md.getColumnLabel(i).toLowerCase();
                        sb.append('"').append(escape(col)).append("\":");
                        Object v = rs.getObject(i);
                        if (v == null) {
                            sb.append("null");
                        } else if (v instanceof Number || v instanceof Boolean) {
                            sb.append(v.toString());
                        } else {
                            sb.append('"').append(escape(v.toString())).append('"');
                        }
                    }
                    sb.append('}');
                    System.out.println(sb.toString());
                }
            }
        }
    }

    private static String escape(String s) {
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r");
    }
}
