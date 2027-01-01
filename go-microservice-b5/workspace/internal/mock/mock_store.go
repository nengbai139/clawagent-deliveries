// Package mock 提供与 store.Repository 同构的内存替身，
// 供只需要验证 HTTP 层校验逻辑的场景使用（无需真实数据库）。
package mock

import (
	"context"
	"sync"
	"time"

	"example.com/ordersvc/internal/store"
)

// Store 是 store.Repository 的内存实现。
type Store struct {
	mu       sync.Mutex
	nextID   int64
	orders   map[int64]store.Order
	orderNos map[string]int64
}

// New 构造空的内存仓库。
func New() *Store {
	return &Store{
		orders:   make(map[int64]store.Order),
		orderNos: make(map[string]int64),
	}
}

// CreateOrder 实现 store.Repository。
func (s *Store) CreateOrder(_ context.Context, in store.CreateOrderInput) (store.Order, error) {
	in = in.Normalize()
	if err := in.Validate(); err != nil {
		return store.Order{}, err
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	if _, exists := s.orderNos[in.OrderNo]; exists {
		return store.Order{}, store.ErrDuplicateOrderNo
	}
	s.nextID++
	o := store.Order{
		ID:           s.nextID,
		OrderNo:      in.OrderNo,
		CustomerName: in.CustomerName,
		AmountCents:  in.AmountCents,
		Currency:     in.Currency,
		Status:       store.StatusPending,
		CreatedAt:    time.Now().UTC().Format(time.RFC3339),
	}
	s.orders[o.ID] = o
	s.orderNos[o.OrderNo] = o.ID
	return o, nil
}

// GetOrder 实现 store.Repository。
func (s *Store) GetOrder(_ context.Context, id int64) (store.Order, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	o, ok := s.orders[id]
	if !ok {
		return store.Order{}, store.ErrNotFound
	}
	return o, nil
}

var _ store.Repository = (*Store)(nil)
