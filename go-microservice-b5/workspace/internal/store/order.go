package store

import (
	"context"
	"errors"
	"strings"
)

const (
	StatusPending      = "pending"
	DefaultCurrency    = "CNY"
	MaxOrderNoLen      = 64
	MaxCustomerNameLen = 120
)

// 领域错误（HTTP 层只依据这些错误映射状态码，不依赖驱动错误文本）。
var (
	ErrNotFound            = errors.New("order_not_found")
	ErrDuplicateOrderNo    = errors.New("duplicate_order_no")
	ErrInvalidOrderNo      = errors.New("invalid_order_no")
	ErrInvalidCustomerName = errors.New("invalid_customer_name")
	ErrInvalidAmount       = errors.New("invalid_amount")
	ErrInvalidCurrency     = errors.New("invalid_currency")
)

// Order 是订单表的一行。
type Order struct {
	ID           int64  `json:"id"`
	OrderNo      string `json:"order_no"`
	CustomerName string `json:"customer_name"`
	AmountCents  int64  `json:"amount_cents"`
	Currency     string `json:"currency"`
	Status       string `json:"status"`
	CreatedAt    string `json:"created_at"`
}

// CreateOrderInput 是创建订单的领域输入。
type CreateOrderInput struct {
	OrderNo      string
	CustomerName string
	AmountCents  int64
	Currency     string
}

// Normalize 规范化输入（去空白、默认币种）。
func (in CreateOrderInput) Normalize() CreateOrderInput {
	in.OrderNo = strings.TrimSpace(in.OrderNo)
	in.CustomerName = strings.TrimSpace(in.CustomerName)
	in.Currency = strings.ToUpper(strings.TrimSpace(in.Currency))
	if in.Currency == "" {
		in.Currency = DefaultCurrency
	}
	return in
}

// Validate 校验规范化后的输入。
func (in CreateOrderInput) Validate() error {
	if in.OrderNo == "" || len(in.OrderNo) > MaxOrderNoLen {
		return ErrInvalidOrderNo
	}
	if in.CustomerName == "" || len(in.CustomerName) > MaxCustomerNameLen {
		return ErrInvalidCustomerName
	}
	if in.AmountCents < 0 {
		return ErrInvalidAmount
	}
	if len(in.Currency) != 3 {
		return ErrInvalidCurrency
	}
	return nil
}

// Repository 是 HTTP 层依赖的接口；internal/mock 提供同构替身。
type Repository interface {
	CreateOrder(ctx context.Context, in CreateOrderInput) (Order, error)
	GetOrder(ctx context.Context, id int64) (Order, error)
}

// IsUniqueViolation 判断错误是否来自唯一约束冲突。
//
// 使用错误文本判断，保持对 SQLite 驱动具体错误类型的解耦，
// 不绑定某一种 INSERT 实现写法。
func IsUniqueViolation(err error) bool {
	if err == nil {
		return false
	}
	msg := strings.ToLower(err.Error())
	return strings.Contains(msg, "unique constraint failed") ||
		strings.Contains(msg, "constraint failed: unique")
}
