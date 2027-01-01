package verify

import (
	"database/sql"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	_ "modernc.org/sqlite"
)

func openSQLite(path string) (*sql.DB, error) {
	dsn := "file:" + path + "?_pragma=busy_timeout(5000)"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	return db, nil
}

// applySQLText 在一个 SQLite 文件上执行整段 SQL 脚本；出错时关闭连接（未结束的事务随之回滚）。
func applySQLText(dbPath, script string) error {
	if dir := filepath.Dir(dbPath); dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			return err
		}
	}
	db, err := openSQLite(dbPath)
	if err != nil {
		return err
	}
	defer db.Close()
	if _, err := db.Exec(script); err != nil {
		return err
	}
	return nil
}

func applySQLFile(dbPath, sqlPath string) error {
	raw, err := os.ReadFile(sqlPath)
	if err != nil {
		return err
	}
	return applySQLText(dbPath, string(raw))
}

func copyFile(src, dst string) error {
	raw, err := os.ReadFile(src)
	if err != nil {
		return err
	}
	_ = os.Remove(dst + "-wal")
	_ = os.Remove(dst + "-shm")
	_ = os.Remove(dst + "-journal")
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return err
	}
	return os.WriteFile(dst, raw, 0o644)
}

func listTables(db *sql.DB) ([]string, error) {
	rows, err := db.Query(`SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []string
	for rows.Next() {
		var name string
		if err := rows.Scan(&name); err != nil {
			return nil, err
		}
		out = append(out, name)
	}
	return out, rows.Err()
}

func hasTable(db *sql.DB, name string) (bool, error) {
	var n int
	err := db.QueryRow(`SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?`, name).Scan(&n)
	return n > 0, err
}

func tableColumns(db *sql.DB, table string) (map[string]bool, error) {
	rows, err := db.Query(`SELECT name FROM pragma_table_info(?)`, table)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	out := map[string]bool{}
	for rows.Next() {
		var name string
		if err := rows.Scan(&name); err != nil {
			return nil, err
		}
		out[name] = true
	}
	return out, rows.Err()
}

func queryInt(db *sql.DB, q string, args ...any) (int64, error) {
	var n int64
	err := db.QueryRow(q, args...).Scan(&n)
	return n, err
}

func integrityCheck(db *sql.DB) error {
	rows, err := db.Query(`PRAGMA integrity_check`)
	if err != nil {
		return err
	}
	defer rows.Close()
	var msgs []string
	for rows.Next() {
		var s string
		if err := rows.Scan(&s); err != nil {
			return err
		}
		msgs = append(msgs, s)
	}
	if err := rows.Err(); err != nil {
		return err
	}
	if len(msgs) != 1 || msgs[0] != "ok" {
		return fmt.Errorf("integrity_check: %s", strings.Join(msgs, "; "))
	}
	return nil
}

func quoteIdent(s string) string {
	return `"` + strings.ReplaceAll(s, `"`, `""`) + `"`
}

func sqlString(s string) string {
	return "'" + strings.ReplaceAll(s, "'", "''") + "'"
}

// copyTablePreserve 把 srcPath 的单张表（建表 DDL、索引、全部数据）原样复制到 dstPath 的新库。
// 列顺序与约束保持不变，因此候选实现自己加的 CHECK/UNIQUE/额外列都会一起带过去。
func copyTablePreserve(srcPath, dstPath, table string) error {
	_ = os.Remove(dstPath + "-wal")
	_ = os.Remove(dstPath + "-shm")
	_ = os.Remove(dstPath + "-journal")
	if err := os.Remove(dstPath); err != nil && !os.IsNotExist(err) {
		return err
	}
	src, err := sql.Open("sqlite", "file:"+srcPath+"?_pragma=busy_timeout(5000)&mode=ro")
	if err != nil {
		return err
	}
	defer src.Close()

	var ddl string
	if err := src.QueryRow(`SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?`, table).Scan(&ddl); err != nil {
		return fmt.Errorf("table %q not found in migrated db: %w", table, err)
	}
	idxRows, err := src.Query(`SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL`, table)
	if err != nil {
		return err
	}
	var indexDDL []string
	for idxRows.Next() {
		var s string
		if err := idxRows.Scan(&s); err != nil {
			idxRows.Close()
			return err
		}
		indexDDL = append(indexDDL, s)
	}
	idxRows.Close()
	if err := idxRows.Err(); err != nil {
		return err
	}

	if err := os.MkdirAll(filepath.Dir(dstPath), 0o755); err != nil {
		return err
	}
	dst, err := openSQLite(dstPath)
	if err != nil {
		return err
	}
	defer dst.Close()
	if _, err := dst.Exec(ddl); err != nil {
		return fmt.Errorf("create table %s in dst: %w", table, err)
	}
	for _, s := range indexDDL {
		if _, err := dst.Exec(s); err != nil {
			return fmt.Errorf("create index in dst: %w", err)
		}
	}
	if _, err := dst.Exec(`ATTACH DATABASE ` + sqlString(srcPath) + ` AS src`); err != nil {
		return err
	}
	if _, err := dst.Exec(`INSERT INTO main.` + quoteIdent(table) + ` SELECT * FROM src.` + quoteIdent(table)); err != nil {
		return fmt.Errorf("copy rows of %s: %w", table, err)
	}
	if _, err := dst.Exec(`DETACH DATABASE src`); err != nil {
		return err
	}
	return nil
}

// splitMigrated 把迁移后的单库拆成两个服务的库：member.db 只含 member_profiles，
// billing.db 只含 billing_accounts。
func splitMigrated(migratedPath, memberPath, billingPath string) error {
	if err := copyTablePreserve(migratedPath, memberPath, "member_profiles"); err != nil {
		return fmt.Errorf("split member_profiles: %w", err)
	}
	if err := copyTablePreserve(migratedPath, billingPath, "billing_accounts"); err != nil {
		return fmt.Errorf("split billing_accounts: %w", err)
	}
	return nil
}

func sortedKeys(m map[string]bool) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}
