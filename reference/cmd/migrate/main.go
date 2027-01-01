// migrate 是一个本地迁移/拆库小工具（参考解附带，便于离线复现）：
//
//	migrate apply -db <db> -sql <file.sql>
//	    在指定 SQLite 文件上执行一个 SQL 脚本（schema / seed / migrate_up / migrate_down 均可）。
//
//	migrate split -src <migrated.db> -member <member.db> -billing <billing.db>
//	    把迁移后的库按表拆成两个服务的库：
//	    member.db 只含 member_profiles，billing.db 只含 billing_accounts
//	    （表结构、索引、数据原样复制）。
package main

import (
	"database/sql"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	_ "modernc.org/sqlite"
)

func main() {
	if len(os.Args) < 2 {
		usage()
		os.Exit(2)
	}
	var err error
	switch os.Args[1] {
	case "apply":
		err = runApply(os.Args[2:])
	case "split":
		err = runSplit(os.Args[2:])
	default:
		usage()
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "migrate:", err)
		os.Exit(1)
	}
}

func usage() {
	fmt.Fprintln(os.Stderr, "usage: migrate apply -db <db> -sql <file.sql> | migrate split -src <db> -member <db> -billing <db>")
}

func openDB(path string) (*sql.DB, error) {
	dsn := "file:" + path + "?_pragma=busy_timeout(5000)"
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	return db, nil
}

func runApply(args []string) error {
	fs := flag.NewFlagSet("apply", flag.ContinueOnError)
	dbPath := fs.String("db", "", "sqlite database path")
	sqlPath := fs.String("sql", "", "sql script path")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *dbPath == "" || *sqlPath == "" {
		return fmt.Errorf("apply requires -db and -sql")
	}
	raw, err := os.ReadFile(*sqlPath)
	if err != nil {
		return err
	}
	db, err := openDB(*dbPath)
	if err != nil {
		return err
	}
	defer db.Close()
	if _, err := db.Exec(string(raw)); err != nil {
		return fmt.Errorf("apply %s: %w", *sqlPath, err)
	}
	return nil
}

func sqlString(s string) string {
	return "'" + strings.ReplaceAll(s, "'", "''") + "'"
}

func quoteIdent(s string) string {
	return `"` + strings.ReplaceAll(s, `"`, `""`) + `"`
}

// copyTable 把 srcPath 中的单张表（含建表 DDL、索引与全部数据）复制到 dstPath。
func copyTable(srcPath, dstPath, table string) error {
	if err := os.Remove(dstPath); err != nil && !os.IsNotExist(err) {
		return err
	}
	src, err := openDB(srcPath)
	if err != nil {
		return err
	}
	defer src.Close()

	var ddl string
	if err := src.QueryRow(`SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?`, table).Scan(&ddl); err != nil {
		return fmt.Errorf("table %q not found in %s: %w", table, srcPath, err)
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

	dst, err := openDB(dstPath)
	if err != nil {
		return err
	}
	defer dst.Close()
	if _, err := dst.Exec(ddl); err != nil {
		return fmt.Errorf("create %s in %s: %w", table, dstPath, err)
	}
	for _, s := range indexDDL {
		if _, err := dst.Exec(s); err != nil {
			return fmt.Errorf("create index in %s: %w", dstPath, err)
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

func runSplit(args []string) error {
	fs := flag.NewFlagSet("split", flag.ContinueOnError)
	src := fs.String("src", "", "migrated sqlite database path")
	member := fs.String("member", "", "member_svc database path")
	billing := fs.String("billing", "", "billing_svc database path")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *src == "" || *member == "" || *billing == "" {
		return fmt.Errorf("split requires -src, -member and -billing")
	}
	if err := copyTable(*src, *member, "member_profiles"); err != nil {
		return err
	}
	if err := copyTable(*src, *billing, "billing_accounts"); err != nil {
		return err
	}
	fmt.Printf("split ok: member=%s billing=%s\n", filepath.Base(*member), filepath.Base(*billing))
	return nil
}
