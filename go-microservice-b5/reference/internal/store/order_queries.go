package store

import (
	"context"
	"database/sql"
	"errors"
)

// GetOrder 按主键查询订单；不存在时返回 ErrNotFound。
func (r *OrderRepo) GetOrder(ctx context.Context, id int64) (Order, error) {
	var o Order
	err := r.db.QueryRowContext(
		ctx,
		`SELECT id, order_no, customer_name, amount_cents, currency, status, created_at
		 FROM orders WHERE id = ?`,
		id,
	).Scan(&o.ID, &o.OrderNo, &o.CustomerName, &o.AmountCents, &o.Currency, &o.Status, &o.CreatedAt)
	if errors.Is(err, sql.ErrNoRows) {
		return Order{}, ErrNotFound
	}
	if err != nil {
		return Order{}, err
	}
	return o, nil
}
