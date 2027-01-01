package store_test

import (
	"context"
	"errors"
	"path/filepath"
	"testing"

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
 (2, 'team',  6400, 'delinquent', '2026-01-06T09:10:00Z', '2026-01-06T09:10:00Z'),
 (3, 'basic',    0, 'cancelled',  '2026-01-07T10:20:00Z', '2026-01-07T10:20:00Z');`

func newStore(t *testing.T, migrate bool) *store.Store {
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
	return st
}

func TestUpdateAccountStatusSuccess(t *testing.T) {
	st := newStore(t, true)
	acc, err := st.UpdateAccountStatus(context.Background(), 1, "delinquent")
	if err != nil {
		t.Fatalf("update: %v", err)
	}
	if acc.MemberID != 1 || acc.BillingStatus != "delinquent" || acc.PlanCode != "pro" || acc.BalanceCents != 12800 {
		t.Fatalf("unexpected account: %+v", acc)
	}
	got, err := st.GetAccount(context.Background(), 1)
	if err != nil || got.BillingStatus != "delinquent" {
		t.Fatalf("not persisted: %+v err=%v", got, err)
	}
}

func TestUpdateAccountStatusInvalidLeavesRowUnchanged(t *testing.T) {
	st := newStore(t, true)
	before, _ := st.GetAccount(context.Background(), 1)
	if _, err := st.UpdateAccountStatus(context.Background(), 1, "bogus"); !errors.Is(err, store.ErrInvalidInput) {
		t.Fatalf("want ErrInvalidInput, got %v", err)
	}
	after, _ := st.GetAccount(context.Background(), 1)
	if after != before {
		t.Fatalf("row changed after invalid update: before=%+v after=%+v", before, after)
	}
}

func TestUpdateAccountStatusNotFound(t *testing.T) {
	st := newStore(t, true)
	if _, err := st.UpdateAccountStatus(context.Background(), 999, "delinquent"); !errors.Is(err, store.ErrNotFound) {
		t.Fatalf("want ErrNotFound, got %v", err)
	}
}

func TestListAccountsFilterAndNotMigrated(t *testing.T) {
	st := newStore(t, true)
	all, err := st.ListAccounts(context.Background(), "")
	if err != nil || len(all) != 3 {
		t.Fatalf("list all: len=%d err=%v", len(all), err)
	}
	dl, err := st.ListAccounts(context.Background(), "delinquent")
	if err != nil || len(dl) != 1 || dl[0].MemberID != 2 {
		t.Fatalf("list delinquent: %+v err=%v", dl, err)
	}
	empty := newStore(t, false)
	if _, err := empty.ListAccounts(context.Background(), ""); !errors.Is(err, store.ErrNotMigrated) {
		t.Fatalf("want ErrNotMigrated, got %v", err)
	}
	if _, err := empty.GetAccount(context.Background(), 1); !errors.Is(err, store.ErrNotMigrated) {
		t.Fatalf("want ErrNotMigrated on get, got %v", err)
	}
	if _, err := empty.UpdateAccountStatus(context.Background(), 1, "delinquent"); !errors.Is(err, store.ErrNotMigrated) {
		t.Fatalf("want ErrNotMigrated on update, got %v", err)
	}
}
