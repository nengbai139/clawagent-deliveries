package store_test

import (
	"context"
	"path/filepath"
	"testing"

	"membership.local/membership_svc/fixtures"
	"membership.local/membership_svc/internal/store"
)

func newTestStore(t *testing.T) *store.Store {
	t.Helper()
	st, err := store.Open(filepath.Join(t.TempDir(), "test.db"))
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	t.Cleanup(func() { _ = st.Close() })
	if err := st.InitIfEmpty(context.Background(), fixtures.SchemaSQL, fixtures.SeedSQL); err != nil {
		t.Fatalf("init: %v", err)
	}
	return st
}

func TestListAndGetSeedMembers(t *testing.T) {
	st := newTestStore(t)
	ctx := context.Background()
	items, err := st.List(ctx, "")
	if err != nil {
		t.Fatalf("list: %v", err)
	}
	if len(items) != 12 {
		t.Fatalf("want 12 seed members, got %d", len(items))
	}
	for i, m := range items {
		if m.ID != int64(i+1) {
			t.Fatalf("items not ordered by id at %d: got id %d", i, m.ID)
		}
	}
	m, err := st.Get(ctx, 1)
	if err != nil {
		t.Fatalf("get 1: %v", err)
	}
	if m.MemberNo != "M-0001" || m.Name != "陈知远" || m.PlanCode != "pro" || m.BalanceCents != 12800 || m.BillingStatus != "current" {
		t.Fatalf("unexpected member 1: %+v", m)
	}
	suspended, err := st.List(ctx, "suspended")
	if err != nil {
		t.Fatalf("list suspended: %v", err)
	}
	if len(suspended) != 3 {
		t.Fatalf("want 3 suspended members, got %d", len(suspended))
	}
	if _, err := st.Get(ctx, 999999); err != store.ErrNotFound {
		t.Fatalf("want ErrNotFound, got %v", err)
	}
}

func TestUpdateMemberStatusValid(t *testing.T) {
	st := newTestStore(t)
	ctx := context.Background()
	m, err := st.UpdateMemberStatus(ctx, 1, "suspended", "delinquent")
	if err != nil {
		t.Fatalf("update: %v", err)
	}
	if m.Status != "suspended" || m.BillingStatus != "delinquent" {
		t.Fatalf("unexpected member after update: %+v", m)
	}
}

// TestLegacyPartialWriteOnInvalidBillingStatus 记录旧实现的缺陷（REFACTOR-3/4）：
// 第二条 UPDATE 因 CHECK 约束失败时，第一条 UPDATE 已经落库 ⇒ 部分提交。
// 参考解必须把它改成事务，任一步失败则两处都不变。
func TestLegacyPartialWriteOnInvalidBillingStatus(t *testing.T) {
	st := newTestStore(t)
	ctx := context.Background()
	if _, err := st.UpdateMemberStatus(ctx, 1, "suspended", "bogus"); err == nil {
		t.Fatalf("expected CHECK constraint error for invalid billing_status")
	}
	m, err := st.Get(ctx, 1)
	if err != nil {
		t.Fatalf("get after failed update: %v", err)
	}
	if m.Status != "suspended" {
		t.Fatalf("expected legacy partial write (status already committed), got %q", m.Status)
	}
	if m.BillingStatus != "current" {
		t.Fatalf("billing_status should be unchanged, got %q", m.BillingStatus)
	}
}

// TestLegacySchemaIsSingleMixedTable 记录 REFACTOR-1：只有一个混合了资料与账单字段的 members 表。
func TestLegacySchemaIsSingleMixedTable(t *testing.T) {
	st := newTestStore(t)
	rows, err := st.DB().Query(`SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name`)
	if err != nil {
		t.Fatalf("query sqlite_master: %v", err)
	}
	defer rows.Close()
	var tables []string
	for rows.Next() {
		var name string
		if err := rows.Scan(&name); err != nil {
			t.Fatalf("scan: %v", err)
		}
		tables = append(tables, name)
	}
	if len(tables) != 1 || tables[0] != "members" {
		t.Fatalf("expected single legacy table members, got %v", tables)
	}
	cols, err := st.DB().Query(`SELECT name FROM pragma_table_info('members')`)
	if err != nil {
		t.Fatalf("table_info: %v", err)
	}
	defer cols.Close()
	have := map[string]bool{}
	for cols.Next() {
		var name string
		if err := cols.Scan(&name); err != nil {
			t.Fatalf("scan col: %v", err)
		}
		have[name] = true
	}
	for _, c := range []string{"name", "email", "phone", "status", "plan_code", "balance_cents", "billing_status"} {
		if !have[c] {
			t.Fatalf("legacy members table missing column %q (columns: %v)", c, have)
		}
	}
}
