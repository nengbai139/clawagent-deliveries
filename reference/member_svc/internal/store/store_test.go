package store_test

import (
	"context"
	"errors"
	"path/filepath"
	"testing"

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
 (2, 'M-0002', '林晓舟', 'lin.xiaozhou@example.test', NULL,             'suspended', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z'),
 (3, 'M-0003', '周明澈', 'zhou.mingche@example.test', '+8613800000003', 'closed',    '2026-01-07T10:20:00Z', '2026-01-07T10:20:00Z');`

func newStore(t *testing.T, migrate bool) *store.Store {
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
	return st
}

type fakeBilling struct {
	accounts    map[int64]string
	failGet     error
	failUpdate  error
	updateCalls []string
}

func newFakeBilling() *fakeBilling {
	return &fakeBilling{accounts: map[int64]string{1: "current", 2: "delinquent", 3: "cancelled"}}
}

func (f *fakeBilling) GetAccountStatus(_ context.Context, memberID int64) (string, error) {
	if f.failGet != nil {
		return "", f.failGet
	}
	st, ok := f.accounts[memberID]
	if !ok {
		return "", errors.New("billing account not found")
	}
	return st, nil
}

func (f *fakeBilling) UpdateAccountStatus(_ context.Context, memberID int64, billingStatus string) error {
	if f.failUpdate != nil {
		return f.failUpdate
	}
	if _, ok := f.accounts[memberID]; !ok {
		return errors.New("billing account not found")
	}
	f.accounts[memberID] = billingStatus
	f.updateCalls = append(f.updateCalls, billingStatus)
	return nil
}

func TestUpdateMemberStatusDualWriteSuccess(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	ctx := context.Background()
	p, err := st.UpdateMemberStatus(ctx, b, 1, "suspended", "delinquent")
	if err != nil {
		t.Fatalf("update: %v", err)
	}
	if p.Status != "suspended" {
		t.Fatalf("want status suspended, got %q", p.Status)
	}
	if b.accounts[1] != "delinquent" || len(b.updateCalls) != 1 {
		t.Fatalf("billing not updated: %+v", b)
	}
	got, err := st.GetProfile(ctx, 1)
	if err != nil || got.Status != "suspended" {
		t.Fatalf("profile not persisted: %+v err=%v", got, err)
	}
}

func TestUpdateMemberStatusRollsBackLocalWhenBillingUnavailable(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	b.failUpdate = errors.New("dial tcp 127.0.0.1:8082: connect: connection refused")
	if _, err := st.UpdateMemberStatus(context.Background(), b, 1, "suspended", "delinquent"); !errors.Is(err, store.ErrBilling) {
		t.Fatalf("want ErrBilling, got %v", err)
	}
	got, err := st.GetProfile(context.Background(), 1)
	if err != nil {
		t.Fatalf("get: %v", err)
	}
	if got.Status != "active" {
		t.Fatalf("local profile must roll back, got status %q", got.Status)
	}
	if b.accounts[1] != "current" {
		t.Fatalf("billing must be unchanged, got %q", b.accounts[1])
	}
}

func TestUpdateMemberStatusRollsBackLocalWhenBillingGetFails(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	b.failGet = errors.New("billing_svc GET account: HTTP 503")
	if _, err := st.UpdateMemberStatus(context.Background(), b, 1, "suspended", "delinquent"); !errors.Is(err, store.ErrBilling) {
		t.Fatalf("want ErrBilling, got %v", err)
	}
	got, _ := st.GetProfile(context.Background(), 1)
	if got.Status != "active" || len(b.updateCalls) != 0 {
		t.Fatalf("expected no change at all, got status=%q calls=%v", got.Status, b.updateCalls)
	}
}

func TestUpdateMemberStatusInvalidStatusDoesNotTouchBilling(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	if _, err := st.UpdateMemberStatus(context.Background(), b, 1, "bogus", "delinquent"); !errors.Is(err, store.ErrInvalidInput) {
		t.Fatalf("want ErrInvalidInput, got %v", err)
	}
	got, _ := st.GetProfile(context.Background(), 1)
	if got.Status != "active" || b.accounts[1] != "current" || len(b.updateCalls) != 0 {
		t.Fatalf("invalid input must not touch any storage: %+v %+v", got, b)
	}
}

func TestUpdateMemberStatusInvalidBillingStatusDoesNotTouchStorage(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	if _, err := st.UpdateMemberStatus(context.Background(), b, 1, "suspended", "bogus"); !errors.Is(err, store.ErrInvalidInput) {
		t.Fatalf("want ErrInvalidInput, got %v", err)
	}
	got, _ := st.GetProfile(context.Background(), 1)
	if got.Status != "active" || b.accounts[1] != "current" || len(b.updateCalls) != 0 {
		t.Fatalf("invalid billing_status must not touch any storage: %+v %+v", got, b)
	}
}

func TestUpdateMemberStatusNotFound(t *testing.T) {
	st := newStore(t, true)
	b := newFakeBilling()
	if _, err := st.UpdateMemberStatus(context.Background(), b, 999, "suspended", "delinquent"); !errors.Is(err, store.ErrNotFound) {
		t.Fatalf("want ErrNotFound, got %v", err)
	}
	if len(b.updateCalls) != 0 {
		t.Fatalf("billing must not be called for unknown member")
	}
}

func TestListProfilesNotMigrated(t *testing.T) {
	st := newStore(t, false)
	if _, err := st.ListProfiles(context.Background(), ""); !errors.Is(err, store.ErrNotMigrated) {
		t.Fatalf("want ErrNotMigrated, got %v", err)
	}
	if _, err := st.GetProfile(context.Background(), 1); !errors.Is(err, store.ErrNotMigrated) {
		t.Fatalf("want ErrNotMigrated on get, got %v", err)
	}
}

func TestListProfilesFilterAndNotFound(t *testing.T) {
	st := newStore(t, true)
	all, err := st.ListProfiles(context.Background(), "")
	if err != nil || len(all) != 3 {
		t.Fatalf("list all: len=%d err=%v", len(all), err)
	}
	susp, err := st.ListProfiles(context.Background(), "suspended")
	if err != nil || len(susp) != 1 || susp[0].ID != 2 {
		t.Fatalf("list suspended: %+v err=%v", susp, err)
	}
	if _, err := st.GetProfile(context.Background(), 999); !errors.Is(err, store.ErrNotFound) {
		t.Fatalf("want ErrNotFound, got %v", err)
	}
}
