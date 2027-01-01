// Package inventory 实现库存服务的数据层。
//
// 库存是独立的服务（inventory_svc），与订单服务（order_svc）通过 HTTP 通信：
// order_svc 创建订单前调用 inventory_svc 的 reserve 接口预占库存，
// 库存不足时订单创建被拒绝。这构成真正的微服务间通信。
package inventory

import (
	"context"
	"errors"
	"fmt"
	"sync"
)

var ErrInsufficient = errors.New("insufficient_inventory")
var ErrUnknownSKU = errors.New("unknown_sku")

// Store 是库存仓储；并发安全（互斥锁保护内存库存表）。
type Store struct {
	mu   sync.Mutex
	rows map[string]int
}

// New 用给定 SKU 初始库存构造库存仓储。
func New(initial map[string]int) *Store {
	rows := make(map[string]int, len(initial))
	for k, v := range initial {
		rows[k] = v
	}
	return &Store{rows: rows}
}

// Available 返回某 SKU 的当前可用库存（不存在返回 0, false）。
func (s *Store) Available(_ context.Context, sku string) (int, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	v, ok := s.rows[sku]
	return v, ok
}

// Reserve 预占 qty 个库存；不足返回 ErrInsufficient，未知 SKU 返回 ErrUnknownSKU。
func (s *Store) Reserve(_ context.Context, sku string, qty int) error {
	if qty <= 0 {
		return fmt.Errorf("qty must be positive")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	v, ok := s.rows[sku]
	if !ok {
		return ErrUnknownSKU
	}
	if v < qty {
		return ErrInsufficient
	}
	s.rows[sku] = v - qty
	return nil
}
