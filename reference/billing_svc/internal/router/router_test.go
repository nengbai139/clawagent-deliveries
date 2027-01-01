package router_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"membership.local/billing_svc/internal/router"
	"membership.local/billing_svc/internal/store"
)

const billingSchema = `
CREATE TABLE billing_accounts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL UNIQUE,
    plan_code      TEXT NOT NULL,
    balance_cents  INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
    billing_status TEXT NOT NULL DEFAULT 'current' CHECK (billing_status IN ('current','delinquent','cancelled')),
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);`

const billingSeed = `
INSERT INTO billing_accounts (member_id, plan_code, balance_cents, billing_status, created_at, updated_at) VALUES
 (1, 'pro',  12800, 'current',    '2026-01-05T08:00:00Z', '2026-01-05T08:00:00Z'),
 (2, 'team',  6400, 'delinquent', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z');`

func newTestServer(t *testing.T, migrate bool) *httptest.Server {
	t.Helper()
	st, err := store.Open(filepath.Join(t.TempDir(), "billing.db"))
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	t.Cleanup(func() { _ = st.Close() })
	if migrate {
		if _, err := st.DB().Exec(billingSchema); err != nil {
			t.Fatalf("schema: %v", err)
		}
		if _, err := st.DB().Exec(billingSeed); err != nil {
			t.Fatalf("seed: %v", err)
		}
	}
	srv := httptest.NewServer(router.New(st))
	t.Cleanup(srv.Close)
	return srv
}

func doJSON(t *testing.T, method, url, body string) (int, map[string]any, string) {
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
	var buf json.RawMessage
	_ = json.NewDecoder(resp.Body).Decode(&buf)
	var decoded map[string]any
	_ = json.Unmarshal(buf, &decoded)
	return resp.StatusCode, decoded, string(buf)
}

func TestRouterHealthAndListAccountsOnly(t *testing.T) {
	srv := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodGet, srv.URL+"/healthz", "")
	if code != http.StatusOK || body["status"] != "ok" {
		t.Fatalf("healthz: %d %v", code, body)
	}
	code, body, raw := doJSON(t, http.MethodGet, srv.URL+"/api/v1/billing/accounts", "")
	if code != http.StatusOK || int(body["total"].(float64)) != 2 {
		t.Fatalf("list: %d %v", code, body)
	}
	for _, profileKey := range []string{"member_no", "name", "email", "phone"} {
		if strings.Contains(raw, `"`+profileKey+`"`) {
			t.Fatalf("billing response must not contain profile field %q: %s", profileKey, raw)
		}
	}
	code, body, _ = doJSON(t, http.MethodGet, srv.URL+"/api/v1/billing/accounts?billing_status=delinquent", "")
	if code != http.StatusOK || int(body["total"].(float64)) != 1 {
		t.Fatalf("filter: %d %v", code, body)
	}
}

func TestRouterGetAndNotFound(t *testing.T) {
	srv := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodGet, srv.URL+"/api/v1/billing/accounts/1", "")
	if code != http.StatusOK || body["plan_code"] != "pro" || body["billing_status"] != "current" {
		t.Fatalf("get 1: %d %v", code, body)
	}
	code, body, _ = doJSON(t, http.MethodGet, srv.URL+"/api/v1/billing/accounts/999", "")
	if code != http.StatusNotFound || body["error"] != "not_found" {
		t.Fatalf("get 999: %d %v", code, body)
	}
}

func TestRouterUpdateStatus(t *testing.T) {
	srv := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/billing/accounts/1/status", `{"billing_status":"delinquent"}`)
	if code != http.StatusOK || body["billing_status"] != "delinquent" {
		t.Fatalf("update: %d %v", code, body)
	}
	code, body, _ = doJSON(t, http.MethodPut, srv.URL+"/api/v1/billing/accounts/1/status", `{"billing_status":"bogus"}`)
	if code != http.StatusBadRequest || body["error"] != "invalid_input" {
		t.Fatalf("invalid: want 400 invalid_input, got %d %v", code, body)
	}
	code, body, _ = doJSON(t, http.MethodPut, srv.URL+"/api/v1/billing/accounts/999/status", `{"billing_status":"current"}`)
	if code != http.StatusNotFound || body["error"] != "not_found" {
		t.Fatalf("unknown: want 404 not_found, got %d %v", code, body)
	}
}

func TestRouterNotMigratedReturns404(t *testing.T) {
	srv := newTestServer(t, false)
	for _, path := range []string{"/api/v1/billing/accounts", "/api/v1/billing/accounts/1"} {
		code, body, _ := doJSON(t, http.MethodGet, srv.URL+path, "")
		if code != http.StatusNotFound || body["error"] != "not_migrated" {
			t.Fatalf("%s: want 404 not_migrated, got %d %v", path, code, body)
		}
	}
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/billing/accounts/1/status", `{"billing_status":"delinquent"}`)
	if code != http.StatusNotFound || body["error"] != "not_migrated" {
		t.Fatalf("PUT unmigrated: want 404 not_migrated, got %d %v", code, body)
	}
}
