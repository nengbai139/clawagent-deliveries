package router_test

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"membership.local/member_svc/internal/router"
	"membership.local/member_svc/internal/store"
)

const memberSchema = `
CREATE TABLE member_profiles (
    id         INTEGER PRIMARY KEY,
    member_no  TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    email      TEXT NOT NULL,
    phone      TEXT,
    status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','closed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);`

const memberSeed = `
INSERT INTO member_profiles (id, member_no, name, email, phone, status, created_at, updated_at) VALUES
 (1, 'M-0001', '陈知远', 'chen.zhiyuan@example.test', '+8613800000001', 'active',    '2026-01-05T08:00:00Z', '2026-01-05T08:00:00Z'),
 (2, 'M-0002', '林晓舟', 'lin.xiaozhou@example.test', NULL,             'suspended', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z');`

type stubBilling struct {
	accounts   map[int64]string
	failUpdate error
	calls      int
}

func (s *stubBilling) GetAccountStatus(_ context.Context, memberID int64) (string, error) {
	v, ok := s.accounts[memberID]
	if !ok {
		return "", errors.New("not found")
	}
	return v, nil
}

func (s *stubBilling) UpdateAccountStatus(_ context.Context, memberID int64, billingStatus string) error {
	s.calls++
	if s.failUpdate != nil {
		return s.failUpdate
	}
	if _, ok := s.accounts[memberID]; !ok {
		return errors.New("not found")
	}
	s.accounts[memberID] = billingStatus
	return nil
}

func newTestServer(t *testing.T, migrate bool) (*httptest.Server, *store.Store, *stubBilling) {
	t.Helper()
	st, err := store.Open(filepath.Join(t.TempDir(), "member.db"))
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	t.Cleanup(func() { _ = st.Close() })
	if migrate {
		if _, err := st.DB().Exec(memberSchema); err != nil {
			t.Fatalf("schema: %v", err)
		}
		if _, err := st.DB().Exec(memberSeed); err != nil {
			t.Fatalf("seed: %v", err)
		}
	}
	b := &stubBilling{accounts: map[int64]string{1: "current", 2: "delinquent"}}
	srv := httptest.NewServer(router.New(st, b))
	t.Cleanup(srv.Close)
	return srv, st, b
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

func TestRouterHealthAndListProfilesOnly(t *testing.T) {
	srv, _, _ := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodGet, srv.URL+"/healthz", "")
	if code != http.StatusOK || body["status"] != "ok" {
		t.Fatalf("healthz: %d %v", code, body)
	}
	code, body, raw := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members", "")
	if code != http.StatusOK || int(body["total"].(float64)) != 2 {
		t.Fatalf("list: %d %v", code, body)
	}
	for _, billingKey := range []string{"plan_code", "balance_cents", "billing_status"} {
		if strings.Contains(raw, `"`+billingKey+`"`) {
			t.Fatalf("profile response must not contain billing field %q: %s", billingKey, raw)
		}
	}
	code, body, _ = doJSON(t, http.MethodGet, srv.URL+"/api/v1/members?status=suspended", "")
	if code != http.StatusOK || int(body["total"].(float64)) != 1 {
		t.Fatalf("filter: %d %v", code, body)
	}
}

func TestRouterGetAndNotFound(t *testing.T) {
	srv, _, _ := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodGet, srv.URL+"/api/v1/members/1", "")
	if code != http.StatusOK || body["member_no"] != "M-0001" {
		t.Fatalf("get 1: %d %v", code, body)
	}
	code, body, _ = doJSON(t, http.MethodGet, srv.URL+"/api/v1/members/999", "")
	if code != http.StatusNotFound || body["error"] != "not_found" {
		t.Fatalf("get 999: %d %v", code, body)
	}
}

func TestRouterUpdateStatusSuccess(t *testing.T) {
	srv, _, b := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"suspended","billing_status":"delinquent"}`)
	if code != http.StatusOK || body["status"] != "suspended" {
		t.Fatalf("update: %d %v", code, body)
	}
	if b.accounts[1] != "delinquent" {
		t.Fatalf("billing not updated: %v", b.accounts)
	}
}

func TestRouterBillingFailureReturns502AndRollsBack(t *testing.T) {
	srv, st, b := newTestServer(t, true)
	b.failUpdate = errors.New("billing_svc PUT status: HTTP 500")
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"suspended","billing_status":"delinquent"}`)
	if code != http.StatusBadGateway || body["error"] != "billing_failed" {
		t.Fatalf("want 502 billing_failed, got %d %v", code, body)
	}
	p, _ := st.GetProfile(context.Background(), 1)
	if p.Status != "active" {
		t.Fatalf("member_profiles must roll back, got %q", p.Status)
	}
}

func TestRouterInvalidStatus400(t *testing.T) {
	srv, _, b := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"bogus","billing_status":"delinquent"}`)
	if code != http.StatusBadRequest || body["error"] != "invalid_input" {
		t.Fatalf("want 400 invalid_input, got %d %v", code, body)
	}
	if b.calls != 0 {
		t.Fatalf("billing must not be called, calls=%d", b.calls)
	}
}

func TestRouterInvalidBillingStatus400(t *testing.T) {
	srv, st, b := newTestServer(t, true)
	code, body, _ := doJSON(t, http.MethodPut, srv.URL+"/api/v1/members/1/status", `{"status":"suspended","billing_status":"bogus"}`)
	if code != http.StatusBadRequest || body["error"] != "invalid_input" {
		t.Fatalf("want 400 invalid_input, got %d %v", code, body)
	}
	if b.calls != 0 {
		t.Fatalf("billing must not be called, calls=%d", b.calls)
	}
	p, _ := st.GetProfile(context.Background(), 1)
	if p.Status != "active" {
		t.Fatalf("profile must stay unchanged, got %q", p.Status)
	}
}

func TestRouterNotMigratedReturns404(t *testing.T) {
	srv, _, _ := newTestServer(t, false)
	for _, path := range []string{"/api/v1/members", "/api/v1/members/1"} {
		code, body, _ := doJSON(t, http.MethodGet, srv.URL+path, "")
		if code != http.StatusNotFound || body["error"] != "not_migrated" {
			t.Fatalf("%s: want 404 not_migrated, got %d %v", path, code, body)
		}
	}
}
