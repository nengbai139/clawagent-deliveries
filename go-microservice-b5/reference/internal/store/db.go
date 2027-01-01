package store

import (
	"database/sql"
	"errors"
	"fmt"

	_ "modernc.org/sqlite"
)

// DSN 组装 SQLite 连接串：
//   - busy_timeout：并发写入时等待锁而不是立刻报 SQLITE_BUSY；
//   - journal_mode(WAL)：读写并发；
//   - _txlock=immediate：写事务一开始就拿写锁，避免读后升级写触发 SQLITE_BUSY_SNAPSHOT。
func DSN(dbPath string, busyTimeoutMS int) string {
	return fmt.Sprintf(
		"file:%s?_pragma=busy_timeout(%d)&_pragma=journal_mode(WAL)&_txlock=immediate",
		dbPath, busyTimeoutMS,
	)
}

// Open 打开 SQLite 数据库并配置连接池。
func Open(dbPath string, busyTimeoutMS, maxOpenConns int) (*sql.DB, error) {
	db, err := sql.Open("sqlite", DSN(dbPath, busyTimeoutMS))
	if err != nil {
		return nil, err
	}
	if maxOpenConns > 0 {
		db.SetMaxOpenConns(maxOpenConns)
		db.SetMaxIdleConns(maxOpenConns)
	}
	if err := db.Ping(); err != nil {
		_ = db.Close()
		return nil, err
	}
	return db, nil
}

// EnsureOrdersTable 在服务启动时检查迁移是否已执行（fail-closed，不自动建表）。
func EnsureOrdersTable(db *sql.DB) error {
	var name string
	err := db.QueryRow(
		`SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'orders'`,
	).Scan(&name)
	if errors.Is(err, sql.ErrNoRows) {
		return fmt.Errorf("orders table is missing: run `go run ./cmd/migrate up` with ORDERS_DB_PATH pointed at the same database")
	}
	if err != nil {
		return err
	}
	return nil
}
