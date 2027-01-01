// Package inventoryclient 是订单服务（order_svc）调用库存服务（inventory_svc）的 HTTP 客户端。
//
// 这是微服务间通信的关键：order_svc 创建订单前，通过 HTTP 调用 inventory_svc
// 的 /api/v1/inventory/reserve 预占库存；库存不足（409 insufficient_inventory）时
// 订单创建被拒绝，从而把两个服务用接口边界隔离开。
package inventoryclient

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

// Client 是库存服务的 HTTP 客户端。
type Client struct {
	BaseURL string
	HTTP    *http.Client
}

// New 构造指向 inventory_svc 的客户端（默认 http://127.0.0.1:8081）。
func New(baseURL string) *Client {
	return &Client{
		BaseURL: strings.TrimRight(baseURL, "/"),
		HTTP:    &http.Client{Timeout: 2 * time.Second},
	}
}

// ErrInsufficientInventory 表示库存不足。
type ErrInsufficientInventory struct {
	SKU string
}

func (e *ErrInsufficientInventory) Error() string {
	return fmt.Sprintf("insufficient inventory for sku %q", e.SKU)
}

// Reserve 预占 sku 的 qty 个库存；库存不足返回 *ErrInsufficientInventory。
func (c *Client) Reserve(ctx context.Context, sku string, qty int) error {
	payload, err := json.Marshal(map[string]any{"sku": sku, "qty": qty})
	if err != nil {
		return fmt.Errorf("marshal reserve request: %w", err)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.BaseURL+"/api/v1/inventory/reserve", bytes.NewReader(payload))
	if err != nil {
		return fmt.Errorf("build reserve request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := c.HTTP.Do(req)
	if err != nil {
		return fmt.Errorf("inventory reserve request failed: %w", err)
	}
	defer resp.Body.Close()

	switch resp.StatusCode {
	case http.StatusOK:
		return nil
	case http.StatusConflict:
		return &ErrInsufficientInventory{SKU: sku}
	default:
		var buf bytes.Buffer
		_, _ = buf.ReadFrom(resp.Body)
		return fmt.Errorf("inventory reserve returned %d: %s", resp.StatusCode, strings.TrimSpace(buf.String()))
	}
}
