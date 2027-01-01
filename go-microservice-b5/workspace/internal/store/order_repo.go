package store

import (
	"context"
	"time"
)

// CreateOrder 是初始 workspace 的不完整实现，存在两处待修复缺陷：
//  1. 没有在事务内做 order_no 存在性检查，直接插入；
//  2. 任意失败路径都直接 return，没有调用 tx.Rollback()，事务连接会泄漏；
//     且未把唯一约束冲突映射为 ErrDuplicateOrderNo。
//
// 修复后应与 reference/internal/store/order_repo.go 行为一致：
// 事务内完成存在性检查与插入，任一步失败都回滚，唯一约束冲突返回 ErrDuplicateOrderNo。
func (r *OrderRepo) CreateOrder(ctx context.Context, in CreateOrderInput) (Order, error) {
	in = in.Normalize()
	if err := in.Validate(); err != nil {
		return Order{}, err
	}

	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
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
		// 缺陷：未回滚事务，且未映射唯一约束冲突。
		return Order{}, err
	}

	id, err := res.LastInsertId()
	if err != nil {
		// 缺陷：未回滚事务。
		return Order{}, err
	}

	if err := tx.Commit(); err != nil {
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
