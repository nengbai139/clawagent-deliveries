// Package billingclient 是 member_svc 调用 billing_svc HTTP 接口的客户端。
package billingclient

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

// ErrNotFound 表示 billing_svc 中没有该会员的账单账户。
var ErrNotFound = errors.New("billing_not_found")

type HTTPClient struct {
	BaseURL string
	Client  *http.Client
}

// New 创建指向 billing_svc（BILLING_BASE_URL，默认 http://127.0.0.1:8082）的客户端。
func New(baseURL string) *HTTPClient {
	return &HTTPClient{
		BaseURL: strings.TrimRight(baseURL, "/"),
		Client:  &http.Client{Timeout: 2 * time.Second},
	}
}

func (c *HTTPClient) GetAccountStatus(ctx context.Context, memberID int64) (string, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet,
		fmt.Sprintf("%s/api/v1/billing/accounts/%d", c.BaseURL, memberID), nil)
	if err != nil {
		return "", err
	}
	resp, err := c.Client.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		return "", ErrNotFound
	}
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("billing_svc GET account: HTTP %d", resp.StatusCode)
	}
	var acc struct {
		BillingStatus string `json:"billing_status"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&acc); err != nil {
		return "", err
	}
	if acc.BillingStatus == "" {
		return "", fmt.Errorf("billing_svc GET account: empty billing_status")
	}
	return acc.BillingStatus, nil
}

func (c *HTTPClient) UpdateAccountStatus(ctx context.Context, memberID int64, billingStatus string) error {
	body, err := json.Marshal(map[string]string{"billing_status": billingStatus})
	if err != nil {
		return err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPut,
		fmt.Sprintf("%s/api/v1/billing/accounts/%d/status", c.BaseURL, memberID), bytes.NewReader(body))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	resp, err := c.Client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusOK {
		_, _ = io.Copy(io.Discard, resp.Body)
		return nil
	}
	if resp.StatusCode == http.StatusNotFound {
		return ErrNotFound
	}
	msg, _ := io.ReadAll(io.LimitReader(resp.Body, 512))
	return fmt.Errorf("billing_svc PUT status: HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(msg)))
}
