package store

import "database/sql"

// OrderRepo 基于 SQLite 实现 Repository。
type OrderRepo struct {
	db *sql.DB
}

// NewOrderRepo 构造订单仓储。
func NewOrderRepo(db *sql.DB) *OrderRepo {
	return &OrderRepo{db: db}
}

var _ Repository = (*OrderRepo)(nil)
