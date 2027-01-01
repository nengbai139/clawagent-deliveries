package store

import (
	"context"
	"database/sql"
	"errors"
	"time"
)

// CreateOrder 在事务内完成「存在性检查 + 插入」，失败一律回滚；
// 并发窗口由数据库层的 UNIQUE(order_no) 约束兜底，冲突映射为 ErrDuplicateOrderNo。
func (r *OrderRepo) CreateOrder(ctx context.Context, in CreateOrderInput) (Order, error) {
	in = in.Normalize()
	if err := in.Validate(); err != nil {
		return Order{}, err
	}

	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return Order{}, err
	}
	defer func() { _ = tx.Rollback() }()

	var existingID int64
	err = tx.QueryRowContext(ctx, `SELECT id FROM orders WHERE order_no = ?`, in.OrderNo).Scan(&existingID)
	switch {
	case err == nil:
		return Order{}, ErrDuplicateOrderNo
	case errors.Is(err, sql.ErrNoRows):
		// 继续插入
	default:
		return Order{}, err
	}

	now := time.Now().UTC().Format(time.RFC3339)
	res, err := tx.ExecContext(
		ctx,
		`INSERT INTO orders (order_no, customer_name, amount_cents, currency, status, created_at)
		 VALUES (?, ?, ?, ?, ?, ?)`,
		in.OrderNo, in.CustomerName, in.AmountCents, in.Currency, StatusPending, now,
	)
	if err != nil {
		if IsUniqueViolation(err) {
			return Order{}, ErrDuplicateOrderNo
		}
		return Order{}, err
	}

	id, err := res.LastInsertId()
	if err != nil {
		return Order{}, err
	}
	if err := tx.Commit(); err != nil {
		if IsUniqueViolation(err) {
			return Order{}, ErrDuplicateOrderNo
		}
		return Order{}, err
	}

	return Order{
		ID:           id,
		OrderNo:      in.OrderNo,
		CustomerName: in.CustomerName,
		AmountCents:  in.AmountCents,
		Currency:     in.Currency,
		Status:       StatusPending,
		CreatedAt:    now,
	}, nil
}
