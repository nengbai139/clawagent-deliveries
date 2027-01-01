package router_test

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"membership.local/membership_svc/fixtures"
	"membership.local/membership_svc/internal/router"
	"membership.local/membership_svc/internal/store"
)

func newTestServer(t *testing.T) *httptest.Server {
	t.Helper()
	st, err := store.Open(filepath.Join(t.TempDir(), "test.db"))
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	t.Cleanup(func() { _ = st.Close() })
	if err := st.InitIfEmpty(context.Background(), fixtures.SchemaSQL, fixtures.SeedSQL); err != nil {
		t.Fatalf("init: %v", err)
	}
	srv := httptest.NewServer(router.New(st))
	t.Cleanup(srv.Close)
	return srv
}

func doJSON(t *testing.T, method, url, body string) (*http.Response, map[string]any) {
	t.Helper()
	req, err := http.NewRequest(method, url, strings.NewReader(body))
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if body != "" {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("%s %s: %v", method, url, err)
	}
	defer resp.Body.Close()
	var decoded map[string]any
	_ = json.NewDecoder(resp.Body).Decode(&decoded)
	return resp, decoded
}

func TestHealthAndList(t *testing.T) {
	srv := newTestServer(t)
	resp, body := doJSON(t, http.MethodGet, srv.URL+"/healthz", "")
	if resp.StatusCode != http.StatusOK || body["status"] != "ok" {
		t.Fatalf("healthz: status=%d body=%v", resp.StatusCode, body)
	}

	resp, body = doJSON(t, http.MethodGet, srv.URL+"/api/v1/members", "")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("list: status=%d", resp.StatusCode)
	}
	if int(body["total"].(float64)) != 12 {
		t.Fatalf("want total 12, got %v", body["total"])
	}
	items := body["items"].([]any)
	if len(items) != 12 {
		t.Fatalf("want 12 items, got %d", len(items))
	}
	first := items[0].(map[string]any)
	// 旧接口把资料字段与账单字段混在同一个响应对象里（REFACTOR-1）。
	for _, k := range []string{"member_no", "name", "email", "phone", "status", "plan_code", "balance_cents", "billing_status"} {
		if _, ok := first[k]; !ok {
			t.Fatalf("legacy item missing key %q: %v", k, first)
		}
	}
}

func TestListFilterByStatus(t *testing.T) {
	srv := newTestServer(t)
	resp, body := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members?status=closed", "")
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("status=%d", resp.StatusCode)
	}
	if int(body["total"].(float64)) != 2 {
		t.Fatalf("want 2 closed members, got %v", body["total"])
	}
}

func TestGetNotFound(t *testing.T) {
	srv := newTestServer(t)
	resp, body := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members/999999", "")
	if resp.StatusCode != http.StatusNotFound || body["error"] != "not_found" {
		t.Fatalf("want 404 not_found, got %d %v", resp.StatusCode, body)
	}
}

func TestUpdateStatusValid(t *testing.T) {
	srv := newTestServer(t)
	resp, body := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"suspended","billing_status":"delinquent"}`)
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("status=%d body=%v", resp.StatusCode, body)
	}
	if body["status"] != "suspended" || body["billing_status"] != "delinquent" {
		t.Fatalf("unexpected body: %v", body)
	}
	_, got := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members/1", "")
	if got["status"] != "suspended" || got["billing_status"] != "delinquent" {
		t.Fatalf("update not persisted: %v", got)
	}
}

// TestNoBillingRoute 记录 REFACTOR-2：单体没有独立的 /api/v1/billing 路由。
func TestNoBillingRoute(t *testing.T) {
	srv := newTestServer(t)
	resp, _ := doJSON(t, http.MethodGet, srv.URL+"/api/v1/billing/accounts", "")
	if resp.StatusCode != http.StatusNotFound {
		t.Fatalf("expected 404 for missing billing route, got %d", resp.StatusCode)
	}
}

// TestLegacyPartialWriteViaAPI 记录 REFACTOR-3/4：账单字段非法时接口 500，
// 但会员状态已经改掉（无事务边界 ⇒ 部分提交）。
func TestLegacyPartialWriteViaAPI(t *testing.T) {
	srv := newTestServer(t)
	resp, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"suspended","billing_status":"bogus"}`)
	if resp.StatusCode != http.StatusInternalServerError {
		t.Fatalf("expected 500 for CHECK violation, got %d", resp.StatusCode)
	}
	_, got := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members/1", "")
	if got["status"] != "suspended" || got["billing_status"] != "current" {
		t.Fatalf("expected partial write (status changed, billing_status unchanged), got %v", got)
	}
}
